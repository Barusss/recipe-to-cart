import unittest
from unittest.mock import Mock, patch

from app.services.catalog_crawl import discover_gustivela, discover_wikibooks, gustivela_slug
from app.services.recipe_parser import RecipeParseError


class DiscoveryTests(unittest.TestCase):
    def test_only_fixed_russian_card_urls(self):
        for url in ("https://evil.example/ru/recipes/a/", "https://gustivela.com/en/recipes/a/",
                    "https://gustivela.com/ru/recipes/a/?x=1", "https://gustivela.com/ru/recipes/../"):
            self.assertIsNone(gustivela_slug(url))
        self.assertEqual(gustivela_slug("https://gustivela.com/ru/recipes/a/"), "a")

    @patch("app.services.catalog_crawl.fetch")
    def test_discovery_uses_sitemap_index_and_deduplicates(self, fetch):
        fetch.side_effect = [
            b'<sitemapindex xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><sitemap><loc>https://gustivela.com/sitemap-1.xml</loc></sitemap><sitemap><loc>https://evil.example/sitemap.xml</loc></sitemap></sitemapindex>',
            b'<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9"><url><loc>https://gustivela.com/ru/recipes/test/</loc></url><url><loc>https://gustivela.com/ru/recipes/test</loc></url><url><loc>https://gustivela.com/en/recipes/test/</loc></url></urlset>',
        ]
        self.assertEqual(discover_gustivela(Mock()), ["test"])
        self.assertEqual(fetch.call_count, 2)

    @patch("app.services.catalog_crawl.wiki_request")
    def test_wiki_pagination(self, request):
        request.side_effect = [
            {"query": {"categorymembers": [{"title": "Рецепт:Блины"}, {"title": "Other"}]},
             "continue": {"cmcontinue": "abc", "continue": "-||"}},
            {"query": {"categorymembers": [{"title": "Рецепт:Блины"}, {"title": "Рецепт:Салат"}]}},
        ]
        self.assertEqual(discover_wikibooks(Mock()), ["Рецепт:Блины", "Рецепт:Салат"])
        self.assertEqual(request.call_args.args[0]["cmcontinue"], "abc")

    @patch("app.services.catalog_crawl.fetch", return_value=b'<!DOCTYPE foo><urlset/>')
    def test_reject_xml_entities(self, fetch):
        with self.assertRaises(RecipeParseError):
            discover_gustivela(Mock())
