import sqlite3
import tempfile
from pathlib import Path
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import get_user_model, update_session_auth_hash
from django.contrib.auth.decorators import login_required
from django.contrib.auth.forms import PasswordChangeForm
from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST
from core.forms import AccountForm
from .common import manager_required, form_page


@login_required
def settings_page(request):
    return render(request, 'core/settings.html', {'section': 'settings',
        'accounts': get_user_model().objects.order_by('username') if request.user.is_staff else []})


@login_required
def change_password(request):
    form = PasswordChangeForm(request.user, request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        user = form.save()
        update_session_auth_hash(request, user)

        messages.success(request, 'Password updated.')
        return redirect('settings_page')
    return form_page(request, form, 'Change password', 'settings', reverse('settings_page'))


@manager_required
def account_create(request):
    form = AccountForm(request.POST if request.method == 'POST' else None)
    if request.method == 'POST' and form.is_valid():
        form.save()

        messages.success(request, 'Account created.')
        return redirect('settings_page')
    return form_page(request, form, 'Add pharmacist account', 'settings', reverse('settings_page'))


@manager_required
@require_POST
def account_toggle(request, pk):
    user = get_object_or_404(get_user_model(), pk=pk)
    if user.pk == request.user.pk or user.is_superuser:
        messages.error(request, 'Cannot deactivate your own account or a superuser.')
    else:
        with transaction.atomic():
            user.is_active = not user.is_active
            user.save(update_fields=['is_active'])

        messages.success(request, 'Account status updated.')
    return redirect('settings_page')


@manager_required
@require_POST
def backup(request):

    try:
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'backup.sqlite3'
            source = sqlite3.connect(str(settings.DATABASES['default']['NAME']))
            target = sqlite3.connect(str(path))
            try:
                source.backup(target)
            finally:
                target.close()
                source.close()
            data = path.read_bytes()

        response = HttpResponse(data, content_type='application/octet-stream')
        response['Content-Disposition'] = f'attachment; filename="pharmos-{timezone.localdate()}.sqlite3"'
        return response
    except (OSError, sqlite3.Error):
        messages.error(request, 'Backup failed. Retry after stopping other operations.')
        return redirect('settings_page')
