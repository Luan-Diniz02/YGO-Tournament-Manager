"""Entrypoint WSGI para deploy serverless na Vercel (e outros provedores WSGI)."""

from web.app import app

__all__ = ["app"]
