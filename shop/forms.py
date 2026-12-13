from django import forms

from .models import ProductReview


class ProductReviewForm(forms.Form):
    name = forms.CharField(
        required=False, max_length=100,
        widget=forms.TextInput(attrs={'autocomplete': 'nickname', 'placeholder': 'مهمان'}),
        error_messages={'max_length': 'نام شما باید حداکثر ۱۰۰ نویسه باشد.'},
    )
    rating = forms.TypedChoiceField(
        choices=ProductReview.RATING_CHOICES, coerce=int, widget=forms.RadioSelect,
        error_messages={
            'required': 'لطفاً به این محصول امتیاز بدهید.',
            'invalid_choice': 'یک امتیاز بین ۱ تا ۵ انتخاب کنید.',
        },
    )
    comment = forms.CharField(
        max_length=2000,
        widget=forms.Textarea(attrs={'rows': 4, 'placeholder': 'تجربه‌تان از این محصول را بنویسید.'}),
        error_messages={
            'required': 'لطفاً متن نظر را بنویسید.',
            'max_length': 'متن نظر باید حداکثر ۲۰۰۰ نویسه باشد.',
        },
    )
