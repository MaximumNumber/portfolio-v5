from django import forms
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from .models import TouristPlace

User = get_user_model()


class RegisterForm(forms.ModelForm):
    password = forms.CharField(widget=forms.PasswordInput(), label="كلمة المرور", min_length=8)

    class Meta:
        model = User
        fields = ["full_name", "username", "email", "password"]

    def clean_full_name(self):
        name = self.cleaned_data.get("full_name", "").strip()
        if not name:
            raise ValidationError("الاسم الكامل مطلوب.")
        return name

    def clean_username(self):
        import re
        username = self.cleaned_data.get("username", "").strip().lower()
        if not username:
            raise ValidationError("اسم المستخدم مطلوب.")
        if len(username) < 3:
            raise ValidationError("اسم المستخدم يجب أن يكون 3 أحرف على الأقل.")
        if len(username) > 30:
            raise ValidationError("اسم المستخدم لا يمكن أن يتجاوز 30 حرفاً.")
        if not re.match(r'^[a-z0-9][a-z0-9._]*[a-z0-9]$', username) and not re.match(r'^[a-z0-9]$', username):
            raise ValidationError("اسم المستخدم يجب أن يبدأ وينتهي بحرف أو رقم، ويحتوي فقط على أحرف إنجليزية صغيرة وأرقام ونقاط وشرطات سفلية.")
        if '..' in username or '__' in username:
            raise ValidationError("لا يُسمح بنقطتين أو شرطتين متتاليتين.")
        if User.objects.filter(username__iexact=username).exists():
            raise ValidationError("اسم المستخدم هذا مستخدم بالفعل، اختر اسماً آخر.")
        return username

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if User.objects.filter(email=email).exists():
            raise ValidationError("هذا البريد الإلكتروني مسجل بالفعل.")
        return email


class ProfileEditForm(forms.ModelForm):
    class Meta:
        model = User
        fields = ["full_name", "email"]
        labels = {
            "full_name": "الاسم الكامل",
            "email": "البريد الإلكتروني",
        }
        widgets = {
            "full_name": forms.TextInput(attrs={"class": "form-input", "placeholder": "أدخل اسمك الكامل"}),
            "email": forms.EmailInput(attrs={"class": "form-input", "placeholder": "أدخل بريدك الإلكتروني"}),
        }

    def __init__(self, *args, **kwargs):
        self.current_user = kwargs.pop("current_user", None)
        super().__init__(*args, **kwargs)

    def clean_email(self):
        email = self.cleaned_data.get("email", "").strip().lower()
        if self.current_user:
            if User.objects.filter(email=email).exclude(pk=self.current_user.pk).exists():
                raise ValidationError("هذا البريد الإلكتروني مستخدم بالفعل من قِبل حساب آخر.")
        return email

    def clean_full_name(self):
        full_name = self.cleaned_data.get("full_name", "").strip()
        if not full_name:
            raise ValidationError("الاسم الكامل لا يمكن أن يكون فارغاً.")
        return full_name


class ChangePasswordForm(forms.Form):
    old_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-input", "placeholder": "كلمة المرور الحالية"}),
        label="كلمة المرور الحالية",
    )
    new_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-input", "placeholder": "8 أحرف على الأقل"}),
        label="كلمة المرور الجديدة",
        min_length=8,
    )
    confirm_password = forms.CharField(
        widget=forms.PasswordInput(attrs={"class": "form-input", "placeholder": "أعد كتابة كلمة المرور الجديدة"}),
        label="تأكيد كلمة المرور الجديدة",
    )

    def clean(self):
        cleaned_data = super().clean()
        new_password = cleaned_data.get("new_password")
        confirm_password = cleaned_data.get("confirm_password")
        if new_password and confirm_password and new_password != confirm_password:
            raise ValidationError("كلمتا المرور غير متطابقتين.")
        return cleaned_data


CATEGORY_CHOICES = [
    ('', 'اختر الفئة...'),
    ('طبيعة', 'طبيعة'),
    ('تاريخي', 'تاريخي'),
    ('شاطئ', 'شاطئ'),
    ('جبال', 'جبال'),
    ('ثقافي', 'ثقافي'),
    ('ديني', 'ديني'),
    ('متحف', 'متحف'),
    ('ترفيه', 'ترفيه'),
    ('تسوق', 'تسوق'),
    ('مغامرات', 'مغامرات'),
    ('عائلي', 'عائلي'),
    ('فندق', 'فندق'),
    ('مطعم', 'مطعم'),
    ('أخرى', 'أخرى'),
]

SEASON_CHOICES = [
    ('', 'اختر الموسم...'),
    ('طوال العام', 'طوال العام'),
    ('الربيع', 'الربيع'),
    ('الصيف', 'الصيف'),
    ('الخريف', 'الخريف'),
    ('الشتاء', 'الشتاء'),
    ('الربيع والخريف', 'الربيع والخريف'),
    ('الصيف والشتاء', 'الصيف والشتاء'),
]

BUDGET_CHOICES = [
    ('', 'اختر الميزانية...'),
    ('مجاني', 'مجاني'),
    ('منخفض', 'منخفض (أقل من 50$)'),
    ('متوسط', 'متوسط (50$ - 200$)'),
    ('مرتفع', 'مرتفع (200$ - 500$)'),
    ('فاخر', 'فاخر (أكثر من 500$)'),
]

FAMILY_CHOICES = [
    ('', 'اختر...'),
    ('نعم', 'نعم - مناسب للعائلة'),
    ('لا', 'لا - للبالغين فقط'),
    ('جزئياً', 'جزئياً'),
]


class AddPlaceForm(forms.ModelForm):
    category = forms.ChoiceField(
        choices=CATEGORY_CHOICES,
        widget=forms.Select(attrs={'class': 'form-input'}),
        label='الفئة',
        required=True,
    )
    best_visit_season = forms.ChoiceField(
        choices=SEASON_CHOICES,
        widget=forms.Select(attrs={'class': 'form-input'}),
        label='أفضل موسم للزيارة',
        required=False,
    )
    budget_range = forms.ChoiceField(
        choices=BUDGET_CHOICES,
        widget=forms.Select(attrs={'class': 'form-input'}),
        label='نطاق الميزانية',
        required=False,
    )
    family_friendly = forms.ChoiceField(
        choices=FAMILY_CHOICES,
        widget=forms.Select(attrs={'class': 'form-input'}),
        label='مناسب للعائلة؟',
        required=False,
    )

    class Meta:
        model = TouristPlace
        fields = [
            'name', 'city', 'country', 'continent', 'category',
            'description_ar', 'description_en',
            'interests', 'features',
            'best_visit_season', 'budget_range', 'family_friendly',
            'image_url',
            'latitude', 'longitude',
            'address', 'opening_hours', 'phone',
        ]
        labels = {
            'name': 'اسم المكان',
            'city': 'المدينة',
            'country': 'الدولة',
            'continent': 'القارة',
            'description_ar': 'الوصف بالعربية',
            'description_en': 'الوصف بالإنجليزية',
            'interests': 'الاهتمامات (افصل بفاصلة)',
            'features': 'المميزات (افصل بفاصلة)',
            'image_url': 'رابط الصورة (URL)',
            'latitude': 'خط العرض',
            'longitude': 'خط الطول',
            'address': 'العنوان',
            'opening_hours': 'أوقات الدوام',
            'phone': 'رقم الهاتف',
        }
        widgets = {
            'name': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: برج إيفل'}),
            'city': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: باريس'}),
            'country': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: فرنسا'}),
            'continent': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: أوروبا'}),
            'description_ar': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4, 'placeholder': 'أكتب وصفاً مفصلاً للمكان باللغة العربية...'}),
            'description_en': forms.Textarea(attrs={'class': 'form-textarea', 'rows': 4, 'placeholder': 'Write a detailed description in English...'}),
            'interests': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: تاريخ، ثقافة، سياحة'}),
            'features': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: مطعم، مواقف، دليل سياحي'}),
            'image_url': forms.URLInput(attrs={'class': 'form-input', 'placeholder': 'https://example.com/image.jpg'}),
            'latitude': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': 'مثال: 30.0444', 'step': 'any'}),
            'longitude': forms.NumberInput(attrs={'class': 'form-input', 'placeholder': 'مثال: 31.2357', 'step': 'any'}),
            'address': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'العنوان التفصيلي'}),
            'opening_hours': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: 9 صباحاً - 10 مساءً'}),
            'phone': forms.TextInput(attrs={'class': 'form-input', 'placeholder': 'مثال: +966501234567'}),
        }

    def clean_name(self):
        name = self.cleaned_data.get('name', '').strip()
        if not name:
            raise ValidationError('اسم المكان مطلوب.')
        if len(name) < 2:
            raise ValidationError('اسم المكان قصير جداً.')
        return name

    def clean_category(self):
        cat = self.cleaned_data.get('category', '').strip()
        if not cat:
            raise ValidationError('يرجى اختيار فئة للمكان.')
        return cat

    def clean_image_url(self):
        url = self.cleaned_data.get('image_url', '').strip()
        return url
