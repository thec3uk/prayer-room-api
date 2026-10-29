from rest_framework import serializers

from .models import C3Group


class C3GroupSerializer(serializers.ModelSerializer):
    class Meta:
        model = C3Group
        fields = ("id", "name", "slug")
