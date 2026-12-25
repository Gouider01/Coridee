"""Module 1 - User management · Sprint 3 · story 1.10  ·  Owner: Alaaeddine Guouider"""
from django import template

from users.ai.chatbot import first_suggestions

register = template.Library()


@register.simple_tag
def help_first_suggestions():
    """The questions offered when the help chat opens."""
    return first_suggestions()
