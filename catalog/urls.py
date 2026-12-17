from django.urls import path

from . import views


urlpatterns = [
    path("", views.product_list, name="product_list"),

    path(
        "cart/",
        views.cart_detail,
        name="cart_detail",
    ),

    path(
        "cart/add/<slug:slug>/",
        views.add_to_cart,
        name="add_to_cart",
    ),

    path(
        "checkout/",
        views.checkout,
        name="checkout",
    ),

    path(
        "orders/<int:order_id>/success/",
        views.order_success,
        name="order_success",
    ),

    path(
        "<slug:slug>/",
        views.product_detail,
        name="product_detail",
    ),
]