from django import forms

class FormLogin(forms.Form):
    usuario = forms.CharField(max_length=100)
    senha = forms.CharField(max_length=20, widget=forms.PasswordInput())