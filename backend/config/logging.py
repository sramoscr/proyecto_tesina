"""Filtrado de información sensible en los registros técnicos."""

import logging
import re


class PrivacyFilter(logging.Filter):
    """Omite parámetros de consulta y detalles de excepciones en los registros."""

    def filter(self, record):
        if record.name == "django.server" and isinstance(record.args, tuple) and record.args:
            request_line, *fields = record.args
            if isinstance(request_line, str):
                request_line = re.sub(r"(?<=\S)\?[^\s]*", "", request_line)
            record.args = (request_line, *fields)
        if record.name != "django.server" and record.exc_info:
            record.msg = f"{record.getMessage()} ({record.exc_info[0].__name__})"
            record.args = ()
            record.exc_info = None
            record.exc_text = None
        return True
