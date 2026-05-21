import os
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer, ENGLISH_STOP_WORDS
from sklearn.metrics.pairwise import cosine_similarity
from django.shortcuts import render, redirect, get_object_or_404
from django.contrib.auth import authenticate, login, logout, get_user_model
from django.contrib.auth.decorators import login_required
from django.contrib import messages
from django.http import JsonResponse
from django.db.models import Q, Avg, Count
from django.views.decorators.cache import never_cache
from django.views.decorators.vary import vary_on_cookie

from .models import Favorite, Review, TouristPlace, CommentLike, CommentReply
from .forms import RegisterForm, ProfileEditForm, ChangePasswordForm, AddPlaceForm
from .utils import get_weather, arabic_query_expand
from .collaborative_filtering import get_svd_recommendations as get_collaborative_recommendations_svd

User = get_user_model()


def _t(request, ar, en):
    """Return Arabic or English string based on the sLang cookie."""
    return en if request.COOKIES.get('sLang', 'ar') == 'en' else ar


# ─────────────────────────────────────────────
# Arabic ↔ English translation map
# ─────────────────────────────────────────────
ARABIC_TO_ENGLISH_DICT = {
    "الاهرامات": "pyramids", "اهرامات": "pyramids", "هرم": "pyramid",
    "متحف": "museum", "متاحف": "museums",
    "تاريخي": "historical", "تاريخ": "history",
    "شاطئ": "beach", "شواطئ": "beaches", "بحر": "sea",
    "جبل": "mountain", "جبال": "mountains",
    "حديقة": "park", "حدائق": "parks",
    "مطعم": "restaurant", "مطاعم": "restaurants",
    "فندق": "hotel", "فنادق": "hotels",
    "تسوق": "shopping", "مول": "mall",
    "طبيعة": "nature", "غوص": "diving",
    "سفاري": "safari", "عائلة": "family",
    "اطفال": "kids", "رخيص": "budget",
    "غالي": "luxury", "صيف": "summer", "شتاء": "winter",
    "اثار": "monuments", "قلعة": "castle",
    "برج": "tower", "مسجد": "mosque",
    "كنيسة": "church", "معبد": "temple",
    "ثقافي": "cultural", "ديني": "religious",
    "ترفيه": "entertainment", "مغامرات": "adventure",
}

ARABIC_STOP_WORDS = [
    "في", "من", "إلى", "على", "عن", "مع", "هذا", "هذه", "ذلك", "تلك",
    "التي", "الذي", "الذين", "هو", "هي", "هم", "أنا", "أنت", "نحن",
    "كان", "قد", "لقد", "ما", "لا", "لم", "لن", "إن", "أن", "أو", "و",
    "بعد", "قبل", "عند", "إذا", "كل", "بين",
]


def translate_arabic_query(query):
    if not query:
        return ""
    words = query.split()
    translated = []
    for w in words:
        translated.append(w)
        clean_w = w[2:] if w.startswith("ال") and len(w) > 3 else w
        if w in ARABIC_TO_ENGLISH_DICT:
            translated.append(ARABIC_TO_ENGLISH_DICT[w])
        elif clean_w in ARABIC_TO_ENGLISH_DICT:
            translated.append(ARABIC_TO_ENGLISH_DICT[clean_w])
    return " ".join(translated)


def is_arabic_text(text: str) -> bool:
    if not text:
        return False
    for ch in text:
        if "\u0600" <= ch <= "\u06FF":
            return True
    return False


def normalize_arabic(text):
    if not text:
        return ""
    text = text.strip()
    text = text.replace("أ", "ا").replace("إ", "ا").replace("آ", "ا")
    text = text.replace("ة", "ه").replace("ى", "ي")
    words = text.split()
    return " ".join(w[2:] if w.startswith("ال") and len(w) > 3 else w for w in words)


# ─────────────────────────────────────────────
# TF-IDF model (lazy-loaded)
# ─────────────────────────────────────────────
tfidf_vectorizer      = None
places_tfidf_matrix   = None
place_ids_in_tfidf    = []


def initialize_tfidf_model():
    global tfidf_vectorizer, places_tfidf_matrix, place_ids_in_tfidf
    places = TouristPlace.objects.all()
    if not places.exists():
        return
    place_texts = []
    place_ids_in_tfidf = []
    for p in places:
        full_text = (
            f"{p.name} {p.name} {p.city} {p.country} {p.category} "
            f"{p.interests} {p.features} "
            f"{p.description_ar or ''} {p.semantic_description_ar or ''} "
            f"{p.description_en or ''} {p.semantic_description or ''}"
        )
        normalized = normalize_arabic(full_text) if is_arabic_text(full_text) else full_text.lower()
        if p.semantic_description_ar:
            normalized += f" {translate_arabic_query(normalize_arabic(p.semantic_description_ar))}"
        place_texts.append(normalized)
        place_ids_in_tfidf.append(p.id)

    tfidf_vectorizer = TfidfVectorizer(
        stop_words=list(ARABIC_STOP_WORDS) + list(ENGLISH_STOP_WORDS),
        ngram_range=(1, 2),
        min_df=1,
    )
    places_tfidf_matrix = tfidf_vectorizer.fit_transform(place_texts)


def reset_tfidf_model():
    global tfidf_vectorizer, places_tfidf_matrix, place_ids_in_tfidf
    tfidf_vectorizer = None
    places_tfidf_matrix = None
    place_ids_in_tfidf = []


def get_content_recommendations(query=None, source_place_id=None, is_ar=True, top_k=20):
    if query:
        clean_query = query.strip()
        if is_ar:
            norm_q = normalize_arabic(clean_query)
            query_text = translate_arabic_query(norm_q) + " " + norm_q
        else:
            query_text = clean_query.lower()
    elif source_place_id:
        try:
            sp = TouristPlace.objects.get(id=source_place_id)
            raw = (
                f"{sp.name} {sp.city} {sp.country} {sp.category} "
                f"{sp.interests} {sp.features} "
                f"{sp.semantic_description_ar or ''} {sp.semantic_description or ''}"
            )
            if is_ar:
                norm_q = normalize_arabic(raw)
                query_text = translate_arabic_query(norm_q) + " " + norm_q
            else:
                query_text = raw.lower()
        except TouristPlace.DoesNotExist:
            return []
    else:
        return []

    global tfidf_vectorizer, places_tfidf_matrix, place_ids_in_tfidf
    if tfidf_vectorizer is None or places_tfidf_matrix is None:
        initialize_tfidf_model()
        if tfidf_vectorizer is None:
            return []

    query_vector = tfidf_vectorizer.transform([query_text])
    sims = cosine_similarity(query_vector, places_tfidf_matrix).flatten()

    valid_indices = np.where(sims > 0)[0]

    if len(valid_indices) == 0 and query:
        return []

    place_scores = [(place_ids_in_tfidf[i], float(sims[i]) * 100) for i in valid_indices]
    exclude_id = source_place_id

    place_objects = {
        p.id: p for p in TouristPlace.objects.filter(
            id__in=[pid for pid, _ in place_scores]
        ).exclude(id=exclude_id) if p.id != exclude_id
    } if exclude_id else {
        p.id: p for p in TouristPlace.objects.filter(id__in=[pid for pid, _ in place_scores])
    }

    results = []
    for pid, score in place_scores:
        place = place_objects.get(pid)
        if place:
            results.append({"place": place, "content_score": score})

    results.sort(key=lambda x: (x["content_score"], x["place"].rating or 0), reverse=True)
    return results[:top_k]


def _db_fallback_search(query, exclude_ids=None, top_k=20):
    """Direct DB search when TF-IDF returns nothing."""
    qs = TouristPlace.objects.all()
    if exclude_ids:
        qs = qs.exclude(id__in=exclude_ids)
    words = query.split()
    q_filter = Q()
    for word in words:
        if len(word) < 2:
            continue
        q_filter |= (
            Q(name__icontains=word) |
            Q(city__icontains=word) |
            Q(country__icontains=word) |
            Q(category__icontains=word) |
            Q(description_ar__icontains=word) |
            Q(description_en__icontains=word) |
            Q(semantic_description_ar__icontains=word) |
            Q(semantic_description__icontains=word) |
            Q(interests__icontains=word) |
            Q(features__icontains=word)
        )
    if q_filter:
        places = qs.filter(q_filter).order_by('-rating')[:top_k]
        return [{"place": p, "content_score": 50.0} for p in places]
    return []


def _db_search_by_type(query, search_type='all', exclude_ids=None, top_k=20):
    """Targeted DB search restricted to a specific field group."""
    qs = TouristPlace.objects.all()
    if exclude_ids:
        qs = qs.exclude(id__in=exclude_ids)
    words = query.split()
    q_filter = Q()
    for word in words:
        if len(word) < 2:
            continue
        if search_type == 'name':
            q_filter |= (
                Q(name__icontains=word) |
                Q(city__icontains=word) |
                Q(country__icontains=word)
            )
        elif search_type == 'category':
            q_filter |= (
                Q(category__icontains=word) |
                Q(interests__icontains=word)
            )
        elif search_type == 'description':
            q_filter |= (
                Q(description_ar__icontains=word) |
                Q(description_en__icontains=word) |
                Q(semantic_description_ar__icontains=word) |
                Q(semantic_description__icontains=word)
            )
        else:
            q_filter |= (
                Q(name__icontains=word) |
                Q(city__icontains=word) |
                Q(country__icontains=word) |
                Q(category__icontains=word) |
                Q(description_ar__icontains=word) |
                Q(description_en__icontains=word) |
                Q(semantic_description_ar__icontains=word) |
                Q(semantic_description__icontains=word) |
                Q(interests__icontains=word) |
                Q(features__icontains=word)
            )
    if q_filter:
        places = qs.filter(q_filter).order_by('-rating')[:top_k]
        return [{"place": p, "content_score": 70.0} for p in places]
    return []


# ─────────────────────────────────────────────
# Hybrid recommendation for a specific place
# ─────────────────────────────────────────────
def get_hybrid_recommendations_for_place(current_place_id, user_id=None, top_k=5):
    current_place = get_object_or_404(TouristPlace, id=current_place_id)
    is_ar = is_arabic_text(current_place.semantic_description_ar or current_place.name)

    content_results = get_content_recommendations(
        source_place_id=current_place_id, is_ar=is_ar, top_k=top_k * 2
    )
    if not content_results:
        content_results = _db_fallback_search(
            current_place.category or current_place.name,
            exclude_ids=[current_place_id],
            top_k=top_k * 2,
        )

    collab_scores = {}
    content_weight, collab_weight = 0.7, 0.3

    if user_id:
        collab_scores = get_collaborative_recommendations_svd(user_id, top_k=top_k * 2)
        count = Review.objects.filter(user_id=user_id).count()
        if count < 5:
            content_weight, collab_weight = 1.0, 0.0
        elif count < 15:
            content_weight, collab_weight = 0.8, 0.2
        else:
            content_weight, collab_weight = 0.5, 0.5

    hybrid = []
    for res in content_results:
        place = res["place"]
        c_score = res["content_score"]
        raw_coll = collab_scores.get(place.id, 0)
        coll_score = (raw_coll / 5.0) * 100 if raw_coll > 0 else c_score
        final = (c_score * content_weight) + (coll_score * collab_weight)
        hybrid.append({"place": place, "score": round(final, 2)})

    hybrid.sort(key=lambda x: x["score"], reverse=True)
    return [item["place"] for item in hybrid[:top_k]]


# ─────────────────────────────────────────────
# SEARCH
# ─────────────────────────────────────────────
def search(request):
    query = request.GET.get("query", "").strip()
    search_type = request.GET.get("search_type", "all").strip()
    if search_type not in ('all', 'name', 'category', 'description'):
        search_type = 'all'

    if not query:
        return render(request, "recommendation/results.html", {
            "message": _t(request, "يرجى كتابة كلمة للبحث", "Please enter a search term"),
            "results": [],
            "search_type": search_type,
        })

    is_ar = is_arabic_text(query)

    # For targeted field searches use direct DB for precision; otherwise use TF-IDF hybrid
    if search_type in ('name', 'category', 'description'):
        content_results = _db_search_by_type(query, search_type=search_type, top_k=20)
        if not content_results and is_ar:
            translated = translate_arabic_query(normalize_arabic(query))
            content_results = _db_search_by_type(translated + " " + query, search_type=search_type, top_k=20)
    else:
        content_results = get_content_recommendations(query, is_ar=is_ar, top_k=20)
        # Fallback to DB search if TF-IDF returns nothing
        if not content_results:
            search_query = translate_arabic_query(normalize_arabic(query)) if is_ar else query
            content_results = _db_fallback_search(search_query + " " + query, top_k=20)

    collab_scores = {}
    content_weight, collab_weight = 0.7, 0.3

    if request.user.is_authenticated:
        user_id = request.user.id
        count = Review.objects.filter(user_id=user_id).count()
        if count < 5:
            content_weight, collab_weight = 1.0, 0.0
        elif count < 15:
            content_weight, collab_weight = 0.8, 0.2
        else:
            content_weight, collab_weight = 0.5, 0.5

        collab_scores = get_collaborative_recommendations_svd(user_id, top_k=50)

        if collab_weight > 0 and collab_scores:
            existing_ids = {res["place"].id for res in content_results}
            extra_ids = [pid for pid in collab_scores if pid not in existing_ids]
            if extra_ids:
                for p in TouristPlace.objects.filter(id__in=extra_ids[:15]):
                    content_results.append({"place": p, "content_score": 0})

    hybrid_results = []
    for res in content_results:
        place = res["place"]
        c_score = res["content_score"]
        raw_coll = collab_scores.get(place.id, 0)
        coll_score = (raw_coll / 5.0) * 100 if raw_coll > 0 else c_score
        final = (c_score * content_weight) + (coll_score * collab_weight)
        hybrid_results.append({
            "name":           place.name,
            "city":           place.city,
            "country":        place.country,
            "category":       place.category,
            "rating":         place.rating,
            "description_ar": place.description_ar or place.semantic_description_ar or "",
            "description_en": place.description_en or place.semantic_description or "",
            "score":          round(final, 2),
            "place_id":       place.id,
            "image_url":      place.image_url,
            "date_added":     place.date_added,
            "visit_count":    place.visit_count,
        })

    if not hybrid_results:
        return render(request, "recommendation/results.html", {
            "message": _t(request, "لا توجد نتائج مطابقة في قاعدة البيانات، جرب كلمات أخرى", "No matching results found, try different keywords"),
            "query": query,
            "results": [],
            "search_type": search_type,
        })

    sort_by = request.GET.get("sort", "similarity")
    if sort_by == "rating":
        hybrid_results.sort(key=lambda x: x["rating"] or 0, reverse=True)
    elif sort_by == "newest":
        hybrid_results.sort(key=lambda x: x["date_added"], reverse=True)
    elif sort_by == "popular":
        hybrid_results.sort(key=lambda x: x["visit_count"] or 0, reverse=True)
    else:
        hybrid_results.sort(key=lambda x: x["score"], reverse=True)

    results = hybrid_results[:15]
    for item in results:
        if item["city"]:
            item["weather"] = get_weather(item["city"])

    return render(request, "recommendation/results.html", {
        "results": results,
        "query": query,
        "sort": sort_by,
        "search_type": search_type,
    })


# ─────────────────────────────────────────────
# Home page helpers
# ─────────────────────────────────────────────
def _diverse_top_places(limit=8):
    seen_cats = set()
    result = []
    for place in TouristPlace.objects.exclude(category="").order_by('-rating'):
        cat = place.category.strip()
        if cat not in seen_cats:
            seen_cats.add(cat)
            result.append(place)
            if len(result) >= limit:
                break
    if len(result) < limit:
        existing = {p.id for p in result}
        extras = TouristPlace.objects.exclude(id__in=existing).order_by('-rating')[:limit - len(result)]
        result.extend(extras)
    return result


def _content_places_for_interests(interest_terms, limit=8, exclude_ids=None):
    if not interest_terms:
        return []
    query = " ".join(interest_terms)
    results = get_content_recommendations(query=query, is_ar=False, top_k=limit * 2)
    if not results:
        results = _db_fallback_search(query, exclude_ids=exclude_ids, top_k=limit * 2)
    seen = set(exclude_ids or [])
    unique = []
    for r in results:
        p = r["place"]
        if p.id not in seen:
            seen.add(p.id)
            unique.append(p)
        if len(unique) >= limit:
            break
    return unique


@never_cache
@vary_on_cookie
def home(request):
    filter_type = request.GET.get("filter", "suggested")
    filter_category = request.GET.get("category", "").strip()
    top_places = []

    categories = list(
        TouristPlace.objects.exclude(category="")
        .values_list('category', flat=True)
        .distinct()
        .order_by('category')
    )

    # ── Trending (most visited) ──
    if filter_type == "trending":
        top_places = list(
            TouristPlace.objects.order_by('-visit_count', '-rating')[:8]
        )
    # ── Highest rated ──
    elif filter_type == "top_rated":
        top_places = list(
            TouristPlace.objects.filter(rating__isnull=False).order_by('-rating')[:8]
        )
    # ── Newest ──
    elif filter_type == "newest":
        top_places = list(
            TouristPlace.objects.order_by('-date_added')[:8]
        )
    # ── Suggested (default) ──
    else:
        if request.user.is_authenticated:
            user_id = request.user.id
            rated_ids = set(Review.objects.filter(user_id=user_id).values_list('place_id', flat=True))
            user_ratings_count = len(rated_ids)

            if user_ratings_count >= 3:
                collab_scores = get_collaborative_recommendations_svd(user_id, top_k=20)
                if collab_scores:
                    place_ids = [pid for pid in collab_scores.keys() if pid not in rated_ids]
                    places_dict = {p.id: p for p in TouristPlace.objects.filter(id__in=place_ids)}
                    top_places = sorted(
                        [places_dict[pid] for pid in place_ids if pid in places_dict],
                        key=lambda p: collab_scores[p.id],
                        reverse=True
                    )[:8]

            if not top_places and user_ratings_count >= 1:
                rated_reviews = (
                    Review.objects.filter(user_id=user_id)
                    .select_related("place").order_by("-rating")
                )
                interest_terms = []
                for rv in rated_reviews:
                    if rv.place.category:
                        interest_terms.append(rv.place.category)
                    if rv.place.interests:
                        interest_terms.extend(rv.place.interests.split(",")[:2])
                top_places = _content_places_for_interests(
                    interest_terms, limit=8, exclude_ids=list(rated_ids)
                )

            if not top_places:
                fav_places = (
                    Favorite.objects.filter(user_id=user_id)
                    .select_related("place").order_by("-added_date")[:3]
                )
                interest_terms = []
                for fav in fav_places:
                    if fav.place.category:
                        interest_terms.append(fav.place.category)
                    if fav.place.interests:
                        interest_terms.extend(fav.place.interests.split(",")[:2])
                if interest_terms:
                    top_places = _content_places_for_interests(
                        interest_terms, limit=8, exclude_ids=list(rated_ids)
                    )
                else:
                    top_places = _diverse_top_places(limit=8)
                    top_places = [p for p in top_places if p.id not in rated_ids]
        else:
            top_places = _diverse_top_places(limit=8)

    if not top_places:
        top_places = list(TouristPlace.objects.order_by('-rating')[:8])

    # Apply category filter if specified
    if filter_category:
        filtered = [p for p in top_places if p.category.strip().lower() == filter_category.lower()]
        if not filtered:
            filtered = list(TouristPlace.objects.filter(category__iexact=filter_category).order_by('-rating')[:8])
        top_places = filtered

    return render(request, "recommendation/search.html", {
        "top_places": top_places,
        "active_filter": filter_type,
        "filter_category": filter_category,
        "categories": categories,
    })


def search_page(request):
    from django.shortcuts import redirect
    return redirect('home')


# ─────────────────────────────────────────────
# Auth
# ─────────────────────────────────────────────
def register(request):
    if request.method == "POST":
        form = RegisterForm(request.POST)
        if form.is_valid():
            user = form.save(commit=False)
            user.set_password(form.cleaned_data["password"])
            user.save()
            messages.success(request, _t(request, "تم إنشاء الحساب بنجاح!", "Account created successfully!"))
            return redirect("login")
    else:
        form = RegisterForm()
    return render(request, "recommendation/signup.html", {"form": form})


def login_view(request):
    error = None
    next_url = request.GET.get('next', '').strip()
    if request.method == "POST":
        identifier = request.POST.get("username", "").strip()
        password   = request.POST.get("password", "")
        next_url   = request.POST.get('next', next_url).strip()

        # Resolve identifier: email or username
        User = get_user_model()
        email_to_auth = None
        if '@' in identifier:
            email_to_auth = identifier.lower()
        else:
            try:
                found = User.objects.get(username__iexact=identifier)
                email_to_auth = found.email
            except User.DoesNotExist:
                email_to_auth = None

        if email_to_auth:
            user = authenticate(request, username=email_to_auth, password=password)
        else:
            user = None

        if user is not None:
            login(request, user)
            if next_url and next_url.startswith('/') and not next_url.startswith('//'):
                return redirect(next_url)
            return redirect("home")
        else:
            error = _t(request, "البريد الإلكتروني / اسم المستخدم أو كلمة المرور غير صحيحة", "Incorrect email / username or password")
    return render(request, "recommendation/login.html", {"error": error, "next": next_url})


def logout_view(request):
    logout(request)
    return redirect("home")


# ─────────────────────────────────────────────
# Place detail
# ─────────────────────────────────────────────
def place_detail(request, place_id):
    place = get_object_or_404(TouristPlace, id=place_id)

    # Increment visit count (use F() to avoid race condition)
    from django.db.models import F
    TouristPlace.objects.filter(id=place_id).update(visit_count=F('visit_count') + 1)

    user_id      = request.user.id if request.user.is_authenticated else None
    user_rating  = None
    is_favorited = False

    if request.user.is_authenticated:
        try:
            user_rating = Review.objects.get(user=request.user, place=place)
        except Review.DoesNotExist:
            pass
        is_favorited = Favorite.objects.filter(user=request.user, place=place).exists()

    similar_places = get_hybrid_recommendations_for_place(place_id, user_id=user_id, top_k=5)

    reviews = (
        Review.objects.filter(place=place)
        .select_related('user')
        .prefetch_related('replies__user', 'likes')
        .annotate(like_count=Count('likes'))
        .order_by('-review_date')
    )

    user_liked_ids = set()
    if request.user.is_authenticated:
        user_liked_ids = set(
            CommentLike.objects.filter(user=request.user, review__place=place)
            .values_list('review_id', flat=True)
        )

    weather = get_weather(place.city) if place.city else None

    return render(request, "recommendation/place_detail.html", {
        "place":                 place,
        "similar_places":        similar_places,
        "user_rating":           user_rating,
        "is_favorited":          is_favorited,
        "reviews":               reviews,
        "user_liked_review_ids": user_liked_ids,
        "weather":               weather,
    })


# ─────────────────────────────────────────────
# Profile
# ─────────────────────────────────────────────
@login_required
def profile_view(request):
    user      = request.user
    favorites = Favorite.objects.filter(user=user).select_related("place").order_by("-added_date")
    ratings   = Review.objects.filter(user=user).select_related("place").order_by("-review_date")
    added_places = TouristPlace.objects.filter(added_by=user).order_by("-date_added")
    return render(request, "recommendation/profile.html", {
        "user":         user,
        "favorites":    favorites,
        "ratings":      ratings,
        "added_places": added_places,
    })


@login_required
def edit_profile(request):
    user = request.user
    if request.method == "POST":
        form = ProfileEditForm(request.POST, instance=user, current_user=user)
        if form.is_valid():
            form.save()
            messages.success(request, _t(request, "تم تحديث معلوماتك بنجاح!", "Profile updated successfully!"))
            return redirect("profile")
    else:
        form = ProfileEditForm(instance=user, current_user=user)
    return render(request, "recommendation/profile_edit.html", {"form": form})


@login_required
def change_password(request):
    if request.method != "POST":
        return redirect("edit_profile")
    form = ChangePasswordForm(request.POST)
    if form.is_valid():
        if not request.user.check_password(form.cleaned_data["old_password"]):
            messages.error(request, _t(request, "كلمة المرور الحالية غير صحيحة.", "Current password is incorrect."))
        else:
            request.user.set_password(form.cleaned_data["new_password"])
            request.user.save()
            from django.contrib.auth import update_session_auth_hash
            update_session_auth_hash(request, request.user)
            messages.success(request, _t(request, "تم تغيير كلمة المرور بنجاح!", "Password changed successfully!"))
            return redirect("profile")
    else:
        for err in form.non_field_errors():
            messages.error(request, err)
        for field_errs in form.errors.values():
            for err in field_errs:
                messages.error(request, err)
    return redirect("edit_profile")


# Public profile
def user_profile(request, user_id):
    profile_user = get_object_or_404(User, id=user_id, is_active=True)
    reviews      = Review.objects.filter(user=profile_user).select_related("place").order_by("-review_date")
    added_places = TouristPlace.objects.filter(added_by=profile_user).order_by("-date_added")
    return render(request, "recommendation/user_profile.html", {
        "profile_user": profile_user,
        "reviews":      reviews,
        "added_places": added_places,
    })


# ─────────────────────────────────────────────
# Favorites
# ─────────────────────────────────────────────
def add_favorite(request, place_id):
    if not request.user.is_authenticated:
        messages.error(request, _t(request, "يجب تسجيل الدخول أولاً", "Please log in first"))
        return redirect("login")
    place = get_object_or_404(TouristPlace, id=place_id)
    fav, created = Favorite.objects.get_or_create(user=request.user, place=place)
    if created:
        messages.success(request, _t(request, "تمت إضافة المكان إلى المفضلة!", "Place added to favorites!"))
    else:
        messages.info(request, _t(request, "هذا المكان موجود بالفعل في المفضلة.", "This place is already in your favorites."))
    return redirect("place_detail", place_id=place.id)


def remove_favorite(request, place_id):
    if not request.user.is_authenticated:
        return redirect("login")
    Favorite.objects.filter(user=request.user, place_id=place_id).delete()
    return redirect("profile")


@login_required
def toggle_favorite(request, place_id):
    if request.method != "POST":
        return JsonResponse({"error": "method_not_allowed"}, status=405)
    place = get_object_or_404(TouristPlace, id=place_id)
    existing = Favorite.objects.filter(user=request.user, place=place).first()
    if existing:
        existing.delete()
        return JsonResponse({"favorited": False, "message": _t(request, "تمت الإزالة من المفضلة", "Removed from favorites")})
    else:
        Favorite.objects.create(user=request.user, place=place)
        return JsonResponse({"favorited": True, "message": _t(request, "تمت الإضافة إلى المفضلة", "Added to favorites")})


@login_required
def favorites_page(request):
    favs = Favorite.objects.filter(user=request.user).select_related("place").order_by("-added_date")
    return render(request, "recommendation/favorites.html", {"favorites": favs})


# ─────────────────────────────────────────────
# Rating / Review
# ─────────────────────────────────────────────
@login_required
def rate_place(request, place_id):
    if request.method != "POST":
        return redirect("home")

    rating_value = request.POST.get("rating")
    is_ajax = request.headers.get("X-Requested-With") == "XMLHttpRequest"

    if not rating_value:
        if is_ajax:
            return JsonResponse({"success": False, "error": _t(request, "يرجى اختيار تقييم", "Please select a rating")})
        return redirect("place_detail", place_id=place_id)

    place = get_object_or_404(TouristPlace, id=place_id)
    comment_value = request.POST.get("comment", "").strip()

    try:
        rating_float = float(rating_value)
        if not (1.0 <= rating_float <= 5.0):
            raise ValueError
    except (ValueError, TypeError):
        if is_ajax:
            return JsonResponse({"success": False, "error": _t(request, "قيمة التقييم غير صحيحة", "Invalid rating value")})
        messages.error(request, _t(request, "قيمة التقييم غير صحيحة.", "Invalid rating value."))
        return redirect("place_detail", place_id=place_id)

    review, created = Review.objects.update_or_create(
        user=request.user, place=place,
        defaults={'rating': rating_float, 'comment': comment_value}
    )

    avg = Review.objects.filter(place=place).aggregate(Avg('rating'))['rating__avg']
    new_rating = round(avg, 1) if avg is not None else None
    place.rating = new_rating
    place.save(update_fields=['rating'])

    # Reset TF-IDF cache so new ratings affect recommendations
    reset_tfidf_model()

    if is_ajax:
        return JsonResponse({
            "success":          True,
            "message":          _t(request, "تم تسجيل تقييمك بنجاح!" if created else "تم تحديث تقييمك بنجاح!", "Rating submitted!" if created else "Rating updated!"),
            "new_place_rating": new_rating,
            "user_rating":      rating_float,
            "review_id":        review.id,
            "comment":          review.comment,
            "review_date":      review.review_date.strftime("%d/%m/%Y"),
            "user_name":        request.user.full_name,
            "is_new":           created,
        })

    messages.success(request, _t(request, "تم تسجيل تقييمك بنجاح!", "Rating submitted successfully!"))
    return redirect("place_detail", place_id=place_id)


@login_required
def delete_review(request, review_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "method_not_allowed"}, status=405)
    review = get_object_or_404(Review, id=review_id)
    if review.user != request.user:
        return JsonResponse({"success": False, "error": _t(request, "غير مصرح", "Not authorized")}, status=403)
    place = review.place
    review.delete()
    avg = Review.objects.filter(place=place).aggregate(Avg("rating"))["rating__avg"]
    place.rating = round(avg, 1) if avg is not None else None
    place.save(update_fields=['rating'])
    reset_tfidf_model()
    return JsonResponse({"success": True, "message": _t(request, "تم حذف التقييم بنجاح!", "Review deleted successfully!")})


@login_required
def edit_review(request, review_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "method_not_allowed"}, status=405)
    review = get_object_or_404(Review, id=review_id)
    if review.user != request.user:
        return JsonResponse({"success": False, "error": _t(request, "غير مصرح", "Not authorized")}, status=403)
    comment    = request.POST.get("comment", "").strip()
    rating_str = request.POST.get("rating", "").strip()
    if rating_str:
        try:
            rating_val = float(rating_str)
            if not (1.0 <= rating_val <= 5.0):
                raise ValueError
            review.rating = rating_val
        except (ValueError, TypeError):
            return JsonResponse({"success": False, "error": _t(request, "التقييم يجب أن يكون بين 1 و 5", "Rating must be between 1 and 5")}, status=400)
    review.comment = comment
    review.save()
    place = review.place
    avg = Review.objects.filter(place=place).aggregate(Avg("rating"))["rating__avg"]
    place.rating = round(avg, 1) if avg is not None else None
    place.save(update_fields=['rating'])
    reset_tfidf_model()
    return JsonResponse({
        "success":          True,
        "message":          _t(request, "تم تحديث التقييم بنجاح!", "Review updated successfully!"),
        "comment":          review.comment,
        "rating":           review.rating,
        "new_place_rating": place.rating,
    })


@login_required
def toggle_comment_like(request, review_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "method_not_allowed"}, status=405)
    review = get_object_or_404(Review, id=review_id)
    if review.user == request.user:
        return JsonResponse({"success": False, "error": _t(request, "لا يمكنك الإعجاب بتعليقك الخاص", "You cannot like your own review")}, status=400)
    existing = CommentLike.objects.filter(user=request.user, review=review).first()
    if existing:
        existing.delete()
        liked = False
    else:
        CommentLike.objects.create(user=request.user, review=review)
        liked = True
    return JsonResponse({"success": True, "liked": liked, "like_count": review.likes.count()})


@login_required
def add_reply(request, review_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "method_not_allowed"}, status=405)
    review = get_object_or_404(Review, id=review_id)
    text   = request.POST.get("text", "").strip()
    if not text:
        return JsonResponse({"success": False, "error": _t(request, "الرد لا يمكن أن يكون فارغاً", "Reply cannot be empty")}, status=400)
    reply = CommentReply.objects.create(user=request.user, review=review, text=text)
    return JsonResponse({
        "success":  True,
        "reply_id": reply.id,
        "author":   request.user.full_name,
        "text":     reply.text,
        "date":     reply.created_at.strftime("%d/%m/%Y"),
        "is_owner": True,
    })


@login_required
def edit_reply(request, reply_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "method_not_allowed"}, status=405)
    reply = get_object_or_404(CommentReply, id=reply_id)
    if reply.user != request.user:
        return JsonResponse({"success": False, "error": _t(request, "غير مصرح", "Not authorized")}, status=403)
    text = request.POST.get("text", "").strip()
    if not text:
        return JsonResponse({"success": False, "error": _t(request, "الرد لا يمكن أن يكون فارغاً", "Reply cannot be empty")}, status=400)
    reply.text = text
    reply.save()
    return JsonResponse({"success": True, "text": reply.text, "message": _t(request, "تم تحديث الرد بنجاح!", "Reply updated successfully!")})


@login_required
def delete_reply(request, reply_id):
    if request.method != "POST":
        return JsonResponse({"success": False, "error": "method_not_allowed"}, status=405)
    reply = get_object_or_404(CommentReply, id=reply_id)
    if reply.user != request.user:
        return JsonResponse({"success": False, "error": _t(request, "غير مصرح", "Not authorized")}, status=403)
    reply.delete()
    return JsonResponse({"success": True, "message": _t(request, "تم حذف الرد بنجاح!", "Reply deleted successfully!")})


# ─────────────────────────────────────────────
# Add Place (user submission)
# ─────────────────────────────────────────────
@login_required
def add_place(request):
    if request.method == "POST":
        form = AddPlaceForm(request.POST)
        if form.is_valid():
            place = form.save(commit=False)
            place.added_by = request.user
            # Copy description to semantic_description fields for search
            place.semantic_description_ar = place.description_ar
            place.semantic_description    = place.description_en
            place.save()
            reset_tfidf_model()
            messages.success(request, _t(request, f"تم إضافة المكان '{place.name}' بنجاح!", f"Place '{place.name}' added successfully!"))
            return redirect("place_detail", place_id=place.id)
        else:
            messages.error(request, _t(request, "يرجى تصحيح الأخطاء في النموذج.", "Please fix the errors in the form."))
    else:
        form = AddPlaceForm()
    return render(request, "recommendation/add_place.html", {"form": form})
