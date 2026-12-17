from django import forms


class CheckoutForm(forms.Form):
    customer_name = forms.CharField(
        label="Tên người nhận",
        max_length=200,
    )

    email = forms.EmailField(
        label="Email",
    )

    phone = forms.CharField(
        label="Số điện thoại",
        max_length=30,
    )

    shipping_address = forms.CharField(
        label="Địa chỉ giao hàng",
        widget=forms.Textarea(
            attrs={
                "rows": 4,
            }
        ),
    )