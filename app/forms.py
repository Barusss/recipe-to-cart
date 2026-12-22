from decimal import Decimal

from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm


class BootstrapFormMixin:
    """Apply Bootstrap classes and sane browser autocomplete hints."""

    def _style_field(self, name, *, autocomplete=None, autofocus=False):
        field = self.fields[name]
        classes = field.widget.attrs.get("class", "").split()
        if "form-control" not in classes:
            classes.append("form-control")
        field.widget.attrs["class"] = " ".join(classes).strip()
        if autocomplete:
            field.widget.attrs["autocomplete"] = autocomplete
        if autofocus:
            field.widget.attrs["autofocus"] = True


class RegistrationForm(BootstrapFormMixin, UserCreationForm):
    class Meta(UserCreationForm.Meta):
        model = get_user_model()
        fields = ("username",)
        labels = {"username": "Имя пользователя"}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].widget.attrs["placeholder"] = "Например, cook"
        self._style_field("username", autocomplete="username", autofocus=True)
        self.fields["password1"].label = "Пароль"
        self.fields["password2"].label = "Повторите пароль"
        self._style_field("password1", autocomplete="new-password")
        self._style_field("password2", autocomplete="new-password")


class LoginForm(BootstrapFormMixin, AuthenticationForm):
    username = forms.CharField(
        label="Имя пользователя",
        widget=forms.TextInput(attrs={"placeholder": "Ваш логин"}),
    )
    password = forms.CharField(
        label="Пароль",
        strip=False,
        widget=forms.PasswordInput(attrs={"placeholder": "Ваш пароль"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_field("username", autocomplete="username", autofocus=True)
        self._style_field("password", autocomplete="current-password")


class RecipeForm(BootstrapFormMixin, forms.Form):
    title = forms.CharField(
        label="Название",
        max_length=200,
        widget=forms.TextInput(attrs={"placeholder": "Например, блины на молоке"}),
    )
    description = forms.CharField(
        label="Краткое описание",
        required=False,
        widget=forms.Textarea(
            attrs={"rows": 3, "placeholder": "Пара слов о блюде"}
        ),
    )
    instructions = forms.CharField(
        label="Способ приготовления",
        required=False,
        widget=forms.Textarea(
            attrs={
                "rows": 7,
                "placeholder": "Опишите шаги приготовления",
            }
        ),
    )
    servings = forms.IntegerField(
        label="Количество порций",
        min_value=1,
        max_value=32767,
        required=False,
        help_text="Оставьте пустым, если количество порций неизвестно.",
    )
    source_url = forms.URLField(
        label="Ссылка на источник",
        required=False,
        widget=forms.URLInput(attrs={"placeholder": "https://..."}),
    )
    is_published = forms.BooleanField(
        label="Опубликовать рецепт",
        required=False,
        help_text="Опубликованный рецепт будет виден всем пользователям.",
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name in self.fields:
            if name == "is_published":
                self.fields[name].widget.attrs["class"] = "form-check-input"
            else:
                self._style_field(name)
        self._style_field("title", autofocus=True)


class ShoppingListForm(BootstrapFormMixin, forms.Form):
    name = forms.CharField(
        label="Название списка",
        max_length=200,
        widget=forms.TextInput(
            attrs={"placeholder": "Например, Покупки на неделю"}
        ),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self._style_field("name")


class RecipeIngredientForm(BootstrapFormMixin, forms.Form):
    name = forms.CharField(
        label="Продукт",
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "Например, мука"}),
    )
    quantity = forms.DecimalField(
        label="Количество",
        max_digits=10,
        decimal_places=3,
        min_value=Decimal("0.001"),
        required=False,
        widget=forms.NumberInput(
            attrs={"step": "0.001", "min": "0.001", "placeholder": "200"}
        ),
    )
    unit = forms.CharField(
        label="Единица измерения",
        max_length=32,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "г, мл, шт"}),
    )
    note = forms.CharField(
        label="Примечание",
        max_length=200,
        required=False,
        widget=forms.TextInput(attrs={"placeholder": "по вкусу"}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, label in (
            ("name", "Продукт"),
            ("quantity", "Количество"),
            ("unit", "Единица измерения"),
            ("note", "Примечание"),
        ):
            self.fields[name].widget.attrs["aria-label"] = label
            self._style_field(name)

    def clean(self):
        cleaned_data = super().clean()
        name = cleaned_data.get("name", "").strip()
        unit = cleaned_data.get("unit", "").strip()
        note = cleaned_data.get("note", "").strip()
        if not name and (
            cleaned_data.get("quantity") is not None or unit or note
        ):
            self.add_error("name", "Укажите название продукта.")
        cleaned_data["name"] = name
        cleaned_data["unit"] = unit
        cleaned_data["note"] = note
        return cleaned_data
