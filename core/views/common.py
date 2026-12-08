from functools import wraps
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render


def manager_required(view):

    @login_required
    @wraps(view)
    def wrapped(request, *args, **kwargs):
        if not request.user.is_staff:
            messages.error(request, 'Manager privileges are required for that action.')
            return redirect('dashboard')
        return view(request, *args, **kwargs)
    return wrapped


def form_page(request, form, title, section, back, subtitle='', button='Save'):

    return render(request, 'core/form.html', {'form': form, 'title': title, 'section': section,
        'back': back, 'subtitle': subtitle, 'button': button})


def form_errors(request, form):

    for field, errors in form.errors.items():
        label = form.fields[field].label or field if field in form.fields else 'Form'
        for error in errors:
            messages.error(request, f'{label}: {error}')
