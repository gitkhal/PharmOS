from django.contrib.auth.decorators import login_required
from django.db import DatabaseError
from django.http import JsonResponse, Http404
from django.views.decorators.http import require_POST
from core.chat import parse, execute, translate_with_gemini, result, ACTIONS

@login_required
@require_POST
def chat(request):
    text = request.POST.get('message','').strip()
    if not text or len(text)>1000:
        return JsonResponse(result('Enter a message of 1–1000 characters.'))
    try:
        if text == 'confirm':
            command = request.session.pop('chat_pending', '')
            if not command:
                raise ValueError('No pending assistant action.')
            action, fields = parse(command)
            return JsonResponse(execute(request, action, fields))
        request.session.pop('chat_pending', None)
        if text.lower().startswith('ask:'):
            command = translate_with_gemini(text[4:].strip())
            action, fields = parse(command)
            if action in ACTIONS or action in ('reorder','draft'):

                request.session['chat_pending'] = command
                reply = result('Proposed action: '+command)
                reply['confirm'] = True
                return JsonResponse(reply)
            return JsonResponse(execute(request, action, fields))
        action, fields = parse(text)
        return JsonResponse(execute(request,action,fields))
    except (ValueError, KeyError, TypeError, Http404, DatabaseError) as exc:
        return JsonResponse(result(str(exc) if isinstance(exc,ValueError) else 'Invalid record or input, or database busy. Check the command and retry.'))
