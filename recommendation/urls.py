from django.urls import path
from . import views

urlpatterns = [
    path('',                        views.home,            name='home'),
    path('search/',                 views.search,          name='search'),
    path('search-page/',            views.search_page,     name='search_page'),

    path('register/',               views.register,        name='register'),
    path('login/',                  views.login_view,      name='login'),
    path('logout/',                 views.logout_view,     name='logout'),

    # Favorites
    path('favorite/add/<int:place_id>/',    views.add_favorite,    name='add_favorite'),
    path('favorite/remove/<int:place_id>/', views.remove_favorite, name='remove_favorite'),
    path('favorite/toggle/<int:place_id>/', views.toggle_favorite, name='toggle_favorite'),
    path('favorites/',                      views.favorites_page,  name='favorites'),

    # Place detail, rating, add
    path('place/<int:place_id>/',      views.place_detail, name='place_detail'),
    path('place/rate/<int:place_id>/', views.rate_place,   name='rate_place'),
    path('place/add/',                 views.add_place,    name='add_place'),

    # Profile
    path('profile/',                   views.profile_view,    name='profile'),
    path('profile/edit/',              views.edit_profile,    name='edit_profile'),
    path('profile/change-password/',   views.change_password, name='change_password'),
    path('user/<int:user_id>/',        views.user_profile,    name='user_profile'),

    # Review management
    path('review/<int:review_id>/delete/', views.delete_review,       name='delete_review'),
    path('review/<int:review_id>/edit/',   views.edit_review,         name='edit_review'),
    path('review/<int:review_id>/like/',   views.toggle_comment_like, name='toggle_comment_like'),
    path('review/<int:review_id>/reply/',  views.add_reply,           name='add_reply'),

    # Reply management
    path('reply/<int:reply_id>/edit/',   views.edit_reply,   name='edit_reply'),
    path('reply/<int:reply_id>/delete/', views.delete_reply, name='delete_reply'),
]
