from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm


class BootstrapFormMixin:
    """Apply Bootstrap classes and sane browser autocomplete hints."""

    def _style_field(self, name, *, autocomplete=None, autofocus=False):
        field = self.fields[name]
        classes = field.widget.attrs.get("class", "")
        field.widget.attrs["class"] = f"{classes} form-control".strip()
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
