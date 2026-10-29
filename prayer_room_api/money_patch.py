

def model_dict(model):
    """
    This is a hack so I can customise the serialization process
    """
    from .serializers import PrayerPraiseRequestWebhookSerializer
    if model._meta.model_name == 'prayerpraiserequest':
        serializer_class = PrayerPraiseRequestWebhookSerializer
    try:
        model.refresh_from_db()
    except model.DoesNotExist:
        # post_delete: the row is already gone. Serialize the in-memory
        # instance as it was immediately before deletion instead.
        pass
    return serializer_class(instance=model).data


def guard_group_visibility_webhooks():
    """
    Prevent django_webhook from ever firing for group-visibility
    PrayerPraiseRequest instances -- private group content must never reach
    an external webhook subscriber.

    django_webhook connects its own post_save/post_delete listeners inside
    its own AppConfig.ready(), which runs before this app's ready() (app
    order). SignalListener.run is captured as a bound method at connect()
    time, so reassigning SignalListener.run afterwards (like the model_dict
    patch above) would silently do nothing -- the already-registered
    receiver still points at the original function object. Instead,
    disconnect the registered listener by its exact dispatch_uid and
    reconnect a wrapper that no-ops for group-visibility instances and
    otherwise delegates to the original, unchanged.
    """
    from django.db.models.signals import post_delete, post_save
    from django_webhook.signals import SignalListener

    from .models import PrayerPraiseRequest

    def _is_private_group_request(instance):
        return (
            instance is not None
            and getattr(instance, "visibility", None)
            == PrayerPraiseRequest.Visibility.GROUP
        )

    for signal, signal_name in ((post_save, "post_save"), (post_delete, "post_delete")):
        listener = SignalListener(
            signal=signal, signal_name=signal_name, model_cls=PrayerPraiseRequest
        )
        signal.disconnect(sender=PrayerPraiseRequest, dispatch_uid=listener.uid)

        def guarded_run(sender, instance=None, wrapped=listener.run, **kwargs):
            if _is_private_group_request(instance):
                return
            return wrapped(sender=sender, instance=instance, **kwargs)

        signal.connect(
            guarded_run,
            sender=PrayerPraiseRequest,
            weak=False,
            dispatch_uid=listener.uid,
        )
