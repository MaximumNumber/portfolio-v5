from django.db import models
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.validators import MinValueValidator, MaxValueValidator


class UserManager(BaseUserManager):
    def create_user(self, email, password=None, **extra_fields):
        if not email:
            raise ValueError("Email is required")
        email = self.normalize_email(email)
        user = self.model(email=email, **extra_fields)
        user.set_password(password)
        user.save(using=self._db)
        return user

    def create_superuser(self, email, password=None, **extra_fields):
        extra_fields.setdefault("is_staff", True)
        extra_fields.setdefault("is_superuser", True)
        return self.create_user(email, password, **extra_fields)


class User(AbstractBaseUser, PermissionsMixin):
    id                    = models.AutoField(primary_key=True)
    email                 = models.EmailField(unique=True)
    username              = models.CharField(
                                max_length=30,
                                unique=True,
                                null=True,
                                blank=True,
                                db_index=True,
                                help_text="3-30 حرف: أحرف إنجليزية، أرقام، شرطة سفلية، أو نقطة.",
                            )
    full_name             = models.TextField()
    profile_picture       = models.TextField(blank=True)
    account_creation_date = models.DateTimeField(auto_now_add=True)
    last_login            = models.DateTimeField(null=True, blank=True)
    status                = models.TextField(blank=True)
    is_active             = models.BooleanField(default=True)
    is_staff              = models.BooleanField(default=False)

    objects = UserManager()

    USERNAME_FIELD  = "email"
    REQUIRED_FIELDS = ["full_name"]

    class Meta:
        db_table = "users"

    def __str__(self):
        return self.email


class Category(models.Model):
    id   = models.AutoField(primary_key=True)
    name = models.TextField(unique=True)

    class Meta:
        db_table = "categories"

    def __str__(self):
        return self.name


class TouristPlace(models.Model):
    id                      = models.AutoField(primary_key=True)

    name                    = models.TextField()
    city                    = models.TextField(blank=True)
    country                 = models.TextField(blank=True)
    continent               = models.TextField(blank=True)
    category                = models.TextField(blank=True)

    rating                  = models.FloatField(
                                  null=True, blank=True,
                                  validators=[MinValueValidator(0.0), MaxValueValidator(5.0)]
                              )

    description_ar          = models.TextField(blank=True)
    description_en          = models.TextField(blank=True)
    semantic_description    = models.TextField(blank=True)
    semantic_description_ar = models.TextField(blank=True)

    interests               = models.TextField(blank=True)
    features                = models.TextField(blank=True)
    best_visit_season       = models.TextField(blank=True)
    budget_range            = models.TextField(blank=True)
    family_friendly         = models.TextField(blank=True)

    image_url               = models.TextField(blank=True)

    latitude                = models.FloatField(
                                  null=True, blank=True,
                                  validators=[MinValueValidator(-90.0), MaxValueValidator(90.0)]
                              )
    longitude               = models.FloatField(
                                  null=True, blank=True,
                                  validators=[MinValueValidator(-180.0), MaxValueValidator(180.0)]
                              )

    address                 = models.TextField(blank=True)
    opening_hours           = models.TextField(blank=True)
    phone                   = models.TextField(blank=True)
    date_added              = models.DateTimeField(auto_now_add=True)

    added_by                = models.ForeignKey(
                                  'User',
                                  on_delete=models.SET_NULL,
                                  null=True, blank=True,
                                  related_name='added_places',
                                  db_column='added_by_id'
                              )

    visit_count             = models.PositiveIntegerField(default=0)

    class Meta:
        db_table = "tourist_places"

    def __str__(self):
        return f"{self.name} ({self.city}, {self.country})"

    def get_description(self, lang='ar'):
        if lang == 'en':
            return self.description_en or self.semantic_description or self.description_ar or self.semantic_description_ar or ''
        return self.description_ar or self.semantic_description_ar or self.description_en or self.semantic_description or ''

    def get_rating_display(self):
        if self.rating is not None:
            return f"{self.rating:.1f}"
        return "—"


class PlaceCategory(models.Model):
    id       = models.AutoField(primary_key=True)
    place    = models.ForeignKey(
                   TouristPlace, on_delete=models.CASCADE,
                   related_name="place_categories", db_column="place_id"
               )
    category = models.ForeignKey(
                   Category, on_delete=models.CASCADE,
                   related_name="place_categories", db_column="category_id"
               )

    class Meta:
        db_table = "place_categories"

    def __str__(self):
        return f"{self.place.name} → {self.category.name}"


class Review(models.Model):
    id          = models.AutoField(primary_key=True)
    user        = models.ForeignKey(
                      User, on_delete=models.CASCADE,
                      related_name="reviews", db_column="user_id"
                  )
    place       = models.ForeignKey(
                      TouristPlace, on_delete=models.CASCADE,
                      related_name="reviews", db_column="place_id"
                  )
    rating      = models.FloatField(
                      validators=[MinValueValidator(1.0), MaxValueValidator(5.0)]
                  )
    comment     = models.TextField(blank=True)
    review_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "reviews"
        unique_together = ("user", "place")

    def __str__(self):
        return f"Review by {self.user.email} on {self.place.name} ({self.rating}★)"


class Favorite(models.Model):
    id         = models.AutoField(primary_key=True)
    user       = models.ForeignKey(
                     User, on_delete=models.CASCADE,
                     related_name="favorites", db_column="user_id"
                 )
    place      = models.ForeignKey(
                     TouristPlace, on_delete=models.CASCADE,
                     related_name="favorited_by", db_column="place_id"
                 )
    added_date = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "favorites"

    def __str__(self):
        return f"{self.user.email} ♥ {self.place.name}"


class Recommendation(models.Model):
    id                  = models.AutoField(primary_key=True)
    user                = models.ForeignKey(
                              User, on_delete=models.CASCADE,
                              related_name="recommendations", db_column="user_id"
                          )
    place               = models.ForeignKey(
                              TouristPlace, on_delete=models.CASCADE,
                              related_name="recommendations", db_column="place_id"
                          )
    recommendation_type  = models.TextField(blank=True)
    recommendation_score = models.FloatField(null=True, blank=True)
    recommendation_date  = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "recommendations"

    def __str__(self):
        return f"Rec for {self.user.email} → {self.place.name} (score: {self.recommendation_score})"


class CommentLike(models.Model):
    id         = models.AutoField(primary_key=True)
    user       = models.ForeignKey(
                     User, on_delete=models.CASCADE,
                     related_name='comment_likes', db_column='user_id'
                 )
    review     = models.ForeignKey(
                     Review, on_delete=models.CASCADE,
                     related_name='likes', db_column='review_id'
                 )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = 'comment_likes'
        unique_together = ('user', 'review')

    def __str__(self):
        return f"{self.user.email} liked review #{self.review.id}"


class CommentReply(models.Model):
    id         = models.AutoField(primary_key=True)
    user       = models.ForeignKey(
                     User, on_delete=models.CASCADE,
                     related_name='comment_replies', db_column='user_id'
                 )
    review     = models.ForeignKey(
                     Review, on_delete=models.CASCADE,
                     related_name='replies', db_column='review_id'
                 )
    text       = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = 'comment_replies'
        ordering = ['created_at']

    def __str__(self):
        return f"Reply by {self.user.email} on review #{self.review.id}"
