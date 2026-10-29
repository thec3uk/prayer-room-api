from django.contrib.auth.models import User
from django.utils import timezone
from rest_framework import serializers

from small_groups.models import C3Group

from .models import (
    BannedWord,
    HomePageContent,
    Location,
    PrayerInspiration,
    PrayerPraiseRequest,
    PrayerResource,
    Setting,
    UserProfile,
)


class PrayerInspirationSerializer(serializers.ModelSerializer):

    class Meta:
        model = PrayerInspiration
        fields = (
            "verse",
            "content",
        )


class HomePageContentSerializer(serializers.ModelSerializer):

    class Meta:
        model = HomePageContent
        fields = (
            "key",
            "value",
        )


class LocationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Location
        fields = ("name", "slug", "id")


class PrayerPraiseRequestSerializer(serializers.ModelSerializer):
    location = serializers.PrimaryKeyRelatedField(queryset=Location.objects.all())
    location_name = serializers.SlugRelatedField(
        source="location", slug_field="name", read_only=True
    )
    group = serializers.PrimaryKeyRelatedField(
        queryset=C3Group.objects.all(), required=False, allow_null=True
    )
    group_slug = serializers.SlugRelatedField(
        source="group", slug_field="slug", read_only=True
    )
    is_flagged = serializers.SerializerMethodField()
    is_archived = serializers.SerializerMethodField()
    is_approved = serializers.SerializerMethodField()
    is_mine = serializers.SerializerMethodField()
    prayer_count = serializers.IntegerField(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    published_at = serializers.DateTimeField(read_only=True)

    class Meta:
        model = PrayerPraiseRequest
        fields = (
            "id",
            "type",
            "name",
            "content",
            "response_comment",
            "prayer_count",
            "location",
            "location_name",
            "visibility",
            "group",
            "group_slug",
            "is_flagged",
            "is_archived",
            "is_approved",
            "is_mine",
            "created_at",
            "flagged_at",
            "archived_at",
            "approved_at",
            "published_at",
        )

    def get_is_flagged(self, obj):
        return bool(obj.flagged_at)

    def get_is_archived(self, obj):
        return bool(obj.archived_at)

    def get_is_mine(self, obj):
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return obj.created_by_id == request.user.id

    def create(self, validated_data):
        request = self.context.get("request")

        if validated_data.get("visibility") == PrayerPraiseRequest.Visibility.GROUP:
            # Group requests are already authenticated and membership-checked
            # against request.user — use that directly rather than the
            # looser payload-based lookup below (meant for the public flow,
            # where the submitter may not be the authenticated API caller).
            if request:
                validated_data["created_by"] = request.user
            return super().create(validated_data)

        user = None
        if request:
            user_data = request.data.get("user") or {}
            username = user_data.get("username")
            try:
                user = User.objects.get(username=username)
            except User.DoesNotExist:
                if username:
                    # If user does not exist, create a new user
                    email = request.data.get("user", {}).get("email", "")
                    first_name = request.data.get("user", {}).get("name", "")
                    user = User.objects.create_user(
                        username, email, None, first_name=first_name
                    )
            validated_data["created_by"] = user
        # Leave blank if not provided / signed in
        return super().create(validated_data)

    def get_is_approved(self, obj):
        return bool(obj.approved_at)

    def _auto_action(self, choice, text):
        queryset = BannedWord.objects.filter(auto_action=choice).values_list(
            "word", flat=True
        )
        if any(word.lower() in text for word in queryset):
            return timezone.now()
        return None

    def apply_banned_word_moderation(self, content):
        """
        Run the banned-word auto-action check against content, returning the
        resulting archived_at/flagged_at/approved_at. Shared by public
        submission validation and the publish-to-public action, so both run
        the exact same moderation pipeline.
        """
        text_lower = content.lower()
        return {
            "archived_at": self._auto_action(
                BannedWord.AutoActionChoices.archive, text_lower
            ),
            "flagged_at": self._auto_action(
                BannedWord.AutoActionChoices.flag, text_lower
            ),
            "approved_at": self._auto_action(
                BannedWord.AutoActionChoices.approve, text_lower
            ),
        }

    def validate(self, attrs):
        visibility = attrs.get("visibility", PrayerPraiseRequest.Visibility.PUBLIC)

        if visibility == PrayerPraiseRequest.Visibility.GROUP:
            group = attrs.get("group")
            if group is None:
                raise serializers.ValidationError(
                    {"group": "A group is required for group-visibility requests."}
                )
            request = self.context.get("request")
            if request and not group.members.filter(pk=request.user.pk).exists():
                raise serializers.ValidationError(
                    {"group": "You are not a member of this group."}
                )
            # Group requests skip moderation entirely and appear instantly.
            attrs["archived_at"] = None
            attrs["flagged_at"] = None
            attrs["approved_at"] = timezone.now()
            return attrs

        attrs.update(self.apply_banned_word_moderation(attrs["content"]))
        return attrs


class PublishPrayerPraiseRequestSerializer(serializers.Serializer):
    """
    Promotes a group-visibility PrayerPraiseRequest to also be public.
    Bound to an existing instance (self.instance) rather than creating one;
    takes no input fields — see PrayerPraiseRequestViewSet.publish.
    """

    def validate(self, attrs):
        prayer = self.instance
        if prayer.visibility != PrayerPraiseRequest.Visibility.GROUP:
            raise serializers.ValidationError(
                "Only group requests can be published."
            )
        if prayer.published_at is not None:
            raise serializers.ValidationError("This request is already published.")
        return attrs

    def save(self, **kwargs):
        prayer = self.instance
        moderation = PrayerPraiseRequestSerializer().apply_banned_word_moderation(
            prayer.content
        )
        prayer.published_at = timezone.now()
        prayer.archived_at = moderation["archived_at"]
        prayer.flagged_at = moderation["flagged_at"]
        prayer.approved_at = moderation["approved_at"]
        prayer.save()
        return prayer


class PrayerPraiseRequestWebhookSerializer(PrayerPraiseRequestSerializer):
    location = LocationSerializer()


class SettingSerializer(serializers.ModelSerializer):
    class Meta:
        model = Setting
        fields = ("name", "is_enabled", "button_text")


class PrayerResourceSerializer(serializers.ModelSerializer):
    section_name = serializers.SerializerMethodField()

    class Meta:
        model = PrayerResource
        fields = (
            "id",
            "title",
            "description",
            "resource_type",
            "section",
            "section_name",
            "url",
            "content",
            "sort_order",
            "created_at",
            "updated_at",
        )

    def get_section_name(self, obj):
        return obj.section.title if obj.section else None


class UserProfileSerializer(serializers.ModelSerializer):
    name = serializers.SerializerMethodField()

    class Meta:
        model = UserProfile
        fields = [
            "user",
            "name",
            "enable_digest_notifications",
            "enable_response_notifications",
        ]

    def get_name(self, obj):
        return obj.user.get_full_name() or obj.user.username
