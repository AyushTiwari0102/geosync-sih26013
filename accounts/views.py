"""Views for user registration, login, logout, and profile management."""

from django.contrib import messages
from django.contrib.auth import login, logout
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils import timezone

from .forms import UserLoginForm, UserProfileUpdateForm, UserRegistrationForm
from .models import UserProfile


def register_view(request):
    """Handle new operator registration and automatic sign-in."""
    if request.user.is_authenticated:
        return redirect('dashboard:index')

    if request.method == 'POST':
        form = UserRegistrationForm(request.POST)
        if form.is_valid():
            user = form.save()
            login(request, user)
            profile, _ = UserProfile.objects.get_or_create(user=user)
            request.session['user_role'] = profile.role
            request.session['login_timestamp'] = timezone.now().isoformat()
            messages.success(
                request,
                f"Welcome to GeoSync, {user.get_full_name() or user.username}! Your {profile.role} workspace is ready.",
            )
            return redirect('dashboard:index')
        messages.error(request, 'Please correct the highlighted registration errors below.')
    else:
        form = UserRegistrationForm()

    return render(request, 'accounts/register.html', {'form': form})


def login_view(request):
    """Authenticate operator credentials and configure session persistence."""
    if request.user.is_authenticated:
        return redirect('dashboard:index')

    if request.method == 'POST':
        form = UserLoginForm(request, data=request.POST)
        if form.is_valid():
            user = form.get_user()
            login(request, user)
            remember_me = form.cleaned_data.get('remember_me', False)
            request.session.set_expiry(86400 if remember_me else 0)

            profile, _ = UserProfile.objects.get_or_create(user=user)
            request.session['user_role'] = profile.role
            request.session['login_timestamp'] = timezone.now().isoformat()

            messages.success(request, f"Signed in as {user.username} ({profile.role}).")
            next_url = request.GET.get('next') or request.POST.get('next')
            response = redirect(next_url if next_url else 'dashboard:index')
            response.set_cookie('geosync_last_operator', user.username, max_age=604800, samesite='Lax')
            return response
        messages.error(request, 'Invalid username or password. Please verify your credentials.')
    else:
        initial = {}
        last_user = request.COOKIES.get('geosync_last_operator')
        if last_user:
            initial['username'] = last_user
        form = UserLoginForm(request, initial=initial)

    return render(request, 'accounts/login.html', {'form': form})


@login_required
def logout_view(request):
    """Terminate the active user session and redirect to the landing page."""
    username = request.user.username
    logout(request)
    messages.info(request, f"You have been securely logged out from session '{username}'.")
    return redirect('dashboard:home')


@login_required
def profile_view(request):
    """Display and update the authenticated user's profile and active session state."""
    profile, _ = UserProfile.objects.get_or_create(user=request.user)
    if request.method == 'POST':
        form = UserProfileUpdateForm(request.POST, instance=profile)
        if form.is_valid():
            request.user.first_name = form.cleaned_data['first_name'].strip()
            request.user.last_name = form.cleaned_data['last_name'].strip()
            request.user.email = form.cleaned_data['email'].strip().lower()
            request.user.save()
            updated_profile = form.save()
            request.session['user_role'] = updated_profile.role
            messages.success(request, 'Your profile and operational role settings have been updated.')
            return redirect('accounts:profile')
        messages.error(request, 'Could not save profile changes. Please review the form.')
    else:
        form = UserProfileUpdateForm(
            instance=profile,
            initial={
                'first_name': request.user.first_name,
                'last_name': request.user.last_name,
                'email': request.user.email,
            },
        )

    context = {
        'profile': profile,
        'form': form,
        'session_role': request.session.get('user_role', profile.role),
        'login_timestamp': request.session.get('login_timestamp', 'Current Session'),
    }
    return render(request, 'accounts/profile.html', context)
