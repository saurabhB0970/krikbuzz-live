from django.contrib import admin

from .models import Ball, ChatMessage, InningsSummary, Match, Player, Prediction, UserProfile

admin.site.register(UserProfile)
admin.site.register(Match)
admin.site.register(Player)
admin.site.register(Ball)
admin.site.register(Prediction)
admin.site.register(ChatMessage)
admin.site.register(InningsSummary)
