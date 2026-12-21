"""Extra Django field lookups, registered for every model field when ``sdc_core`` is ready."""
from django.db.models import Field, Lookup
from django.db.models.fields.related import ForeignObject
from django.db.models.fields.related_lookups import RelatedLookupMixin


@Field.register_lookup
class NotEqual(Lookup):
    """``field__ne=value``: SQL ``field <> value``. Like SQL, it never matches NULL (use ``__isnull``)."""

    lookup_name = 'ne'

    def as_sql(self, compiler, connection):
        lhs, lhs_params = self.process_lhs(compiler, connection)
        rhs, rhs_params = self.process_rhs(compiler, connection)
        return f'{lhs} <> {rhs}', (*lhs_params, *rhs_params)


@ForeignObject.register_lookup
class RelatedNotEqual(RelatedLookupMixin, NotEqual):
    """``author__ne=3`` (or an instance): relations have their own lookups in Django, like ``RelatedExact``."""
