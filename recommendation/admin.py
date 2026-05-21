from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as BaseUserAdmin
from django.utils.html import format_html
from django.db.models import Count
from django import forms
from .models import TouristPlace, Favorite, Review, CommentLike, CommentReply, Category, PlaceCategory
from django.contrib.auth import get_user_model
import os
import uuid

User = get_user_model()


@admin.register(User)
class CustomUserAdmin(BaseUserAdmin):
    list_display   = ('email', 'username', 'full_name', 'is_staff', 'is_active', 'account_creation_date', 'reviews_count', 'favorites_count')
    list_filter    = ('is_staff', 'is_active')
    search_fields  = ('email', 'username', 'full_name')
    ordering       = ('-account_creation_date',)
    list_per_page  = 25

    fieldsets = (
        (None, {'fields': ('email', 'username', 'password')}),
        ('المعلومات الشخصية', {'fields': ('full_name', 'profile_picture', 'status')}),
        ('الصلاحيات', {'fields': ('is_active', 'is_staff', 'is_superuser', 'groups', 'user_permissions')}),
        ('التواريخ', {'fields': ('last_login', 'account_creation_date'), 'classes': ('collapse',)}),
    )
    add_fieldsets = (
        (None, {
            'classes': ('wide',),
            'fields': ('email', 'username', 'full_name', 'password1', 'password2', 'is_staff', 'is_active'),
        }),
    )
    readonly_fields = ('last_login', 'account_creation_date')

    def reviews_count(self, obj):
        return obj.reviews.count()
    reviews_count.short_description = 'عدد التقييمات'

    def favorites_count(self, obj):
        return obj.favorites.count()
    favorites_count.short_description = 'عدد المفضلة'


class TouristPlaceAdminForm(forms.ModelForm):
    image_file = forms.FileField(
        required=False,
        label='رفع صورة',
        help_text='ارفع صورة مباشرةً (JPG، PNG، WebP) — سيُحدَّث حقل الرابط تلقائياً عند الحفظ.',
        widget=forms.ClearableFileInput(attrs={'accept': 'image/*'}),
    )

    class Meta:
        model = TouristPlace
        fields = '__all__'


@admin.register(TouristPlace)
class TouristPlaceAdmin(admin.ModelAdmin):
    form           = TouristPlaceAdminForm
    list_display   = ('display_image', 'name', 'city', 'country', 'category', 'rating_display', 'visit_count', 'added_by', 'date_added')
    list_filter    = ('category', 'country', 'continent', 'best_visit_season', 'family_friendly')
    search_fields  = ('name', 'city', 'country', 'category', 'description_ar', 'description_en', 'semantic_description_ar', 'semantic_description')
    ordering       = ('-rating', '-date_added')
    list_per_page  = 20
    date_hierarchy = 'date_added'

    fieldsets = (
        ('المعلومات الأساسية', {
            'fields': ('name', 'category', 'rating', 'visit_count', 'added_by'),
            'description': 'الاسم والنوع والتقييم العام للمكان (0.0 – 5.0).',
        }),
        ('الموقع الجغرافي', {
            'fields': ('city', 'country', 'continent', 'address', 'latitude', 'longitude'),
            'classes': ('collapse',),
        }),
        ('الوصف بالعربية', {
            'fields': ('description_ar', 'semantic_description_ar'),
            'description': 'الوصف الكامل والوصف الدلالي باللغة العربية.',
        }),
        ('الوصف بالإنجليزية', {
            'fields': ('description_en', 'semantic_description'),
            'description': 'Full description and semantic description in English.',
        }),
        ('الميزات والاهتمامات', {
            'fields': ('features', 'interests'),
            'classes': ('collapse',),
        }),
        ('التفاصيل السياحية', {
            'fields': ('best_visit_season', 'budget_range', 'family_friendly'),
            'classes': ('collapse',),
        }),
        ('الوسائط والصور', {
            'fields': ('image_file', 'image_url', 'preview_image'),
            'description': 'ارفع صورة مباشرةً (سيُحدِّث الرابط تلقائياً) أو أدخل رابط URL يدوياً.',
        }),
        ('معلومات الاتصال', {
            'fields': ('opening_hours', 'phone'),
            'classes': ('collapse',),
        }),
        ('معلومات النظام', {
            'fields': ('date_added',),
            'classes': ('collapse',),
        }),
    )

    readonly_fields = ('preview_image', 'date_added')

    def display_image(self, obj):
        if obj.image_url:
            return format_html(
                '<img src="{}" style="width:56px;height:56px;border-radius:8px;object-fit:cover;border:1px solid #eee;" onerror="this.style.display=\'none\'"/>',
                obj.image_url,
            )
        return format_html('<span style="color:#999;font-size:11px;">لا توجد صورة</span>')
    display_image.short_description = 'الصورة'

    def preview_image(self, obj):
        if obj.image_url:
            return format_html(
                '<div style="margin-top:8px;">'
                '<img src="{}" style="max-width:400px;max-height:280px;border-radius:12px;box-shadow:0 4px 16px rgba(0,0,0,.15);border:1px solid #eee;" '
                'onerror="this.parentNode.innerHTML=\'<p style=color:red>تعذّر تحميل الصورة – تحقق من الرابط</p>\'"/>'
                '</div>',
                obj.image_url,
            )
        return format_html('<p style="color:#999;font-size:13px;">أدخل رابط الصورة أو ارفع ملفاً لمعاينتها هنا.</p>')
    preview_image.short_description = 'معاينة الصورة'

    def rating_display(self, obj):
        if obj.rating is not None:
            stars = '★' * int(obj.rating) + '☆' * (5 - int(obj.rating))
            return format_html(
                '<span style="color:#C97D2E;font-weight:700;">{}</span> <span style="color:#999;font-size:11px;">({})</span>',
                stars, f"{obj.rating:.1f}"
            )
        return format_html('<span style="color:#ccc;">—</span>')
    rating_display.short_description = 'التقييم'
    rating_display.admin_order_field = 'rating'

    def save_model(self, request, obj, form, change):
        if not change and not obj.added_by:
            obj.added_by = request.user
        img_file = form.cleaned_data.get('image_file')
        if img_file:
            from django.conf import settings as dj_settings
            upload_dir = os.path.join(dj_settings.MEDIA_ROOT, 'places')
            os.makedirs(upload_dir, exist_ok=True)
            ext = os.path.splitext(img_file.name)[1].lower() or '.jpg'
            filename = f"{uuid.uuid4().hex}{ext}"
            filepath = os.path.join(upload_dir, filename)
            with open(filepath, 'wb+') as dest:
                for chunk in img_file.chunks():
                    dest.write(chunk)
            obj.image_url = f"{dj_settings.MEDIA_URL}places/{filename}"
        super().save_model(request, obj, form, change)

    def get_queryset(self, request):
        return super().get_queryset(request).select_related('added_by')


@admin.register(Category)
class CategoryAdmin(admin.ModelAdmin):
    list_display  = ('id', 'name', 'places_count')
    search_fields = ('name',)
    ordering      = ('name',)

    def places_count(self, obj):
        return TouristPlace.objects.filter(category=obj.name).count()
    places_count.short_description = 'عدد الأماكن'


@admin.register(Favorite)
class FavoriteAdmin(admin.ModelAdmin):
    list_display  = ('user', 'place', 'added_date')
    list_filter   = ('added_date',)
    search_fields = ('user__email', 'user__full_name', 'place__name')
    ordering      = ('-added_date',)
    raw_id_fields = ('user', 'place')


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display  = ('user', 'place', 'rating_stars', 'comment_preview', 'review_date')
    list_filter   = ('rating', 'review_date')
    search_fields = ('user__email', 'user__full_name', 'place__name', 'comment')
    ordering      = ('-review_date',)
    raw_id_fields = ('user', 'place')
    readonly_fields = ('review_date',)

    fieldsets = (
        (None, {'fields': ('user', 'place', 'rating', 'comment', 'review_date')}),
    )

    def rating_stars(self, obj):
        stars = '★' * int(obj.rating) + '☆' * (5 - int(obj.rating))
        return format_html('<span style="color:#C97D2E;">{}</span> ({})', stars, obj.rating)
    rating_stars.short_description = 'التقييم'
    rating_stars.admin_order_field = 'rating'

    def comment_preview(self, obj):
        if obj.comment:
            preview = obj.comment[:80] + '...' if len(obj.comment) > 80 else obj.comment
            return preview
        return format_html('<em style="color:#ccc;">لا يوجد تعليق</em>')
    comment_preview.short_description = 'التعليق'


@admin.register(CommentLike)
class CommentLikeAdmin(admin.ModelAdmin):
    list_display  = ('user', 'review', 'created_at')
    list_filter   = ('created_at',)
    search_fields = ('user__email', 'review__place__name')
    ordering      = ('-created_at',)
    raw_id_fields = ('user', 'review')


@admin.register(CommentReply)
class CommentReplyAdmin(admin.ModelAdmin):
    list_display  = ('user', 'review', 'text_preview', 'created_at')
    list_filter   = ('created_at',)
    search_fields = ('user__email', 'review__place__name', 'text')
    ordering      = ('-created_at',)
    raw_id_fields = ('user', 'review')
    readonly_fields = ('created_at', 'updated_at')

    def text_preview(self, obj):
        return obj.text[:80] + '...' if len(obj.text) > 80 else obj.text
    text_preview.short_description = 'نص الرد'


admin.site.site_header  = "لوحة تحكم نظام التوصية السياحي"
admin.site.site_title   = "إدارة السياحة"
admin.site.index_title  = "مرحباً بك في بوابة الإدارة"
