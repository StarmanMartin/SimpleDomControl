"""Field specifications for `sdc_new_model --field` (and `sdc_agent new-model --field`).

A specification is ``name:type[?][:argument]``; a trailing ``?`` makes the field optional:

==============  ==========================  ===============================================
type            argument                    Django field
==============  ==========================  ===============================================
``char``        max length (default 255)    ``CharField``
``text``        –                           ``TextField``
``int``         range ``min..max`` (either  ``IntegerField`` with Min/MaxValueValidator
                bound may be left out)
``float``       range ``min..max``          ``FloatField`` with Min/MaxValueValidator
``bool``        –                           ``BooleanField(default=False)``
``date``        –                           ``DateField``
``datetime``    –                           ``DateTimeField``
``email``       –                           ``EmailField``
``fk``          model (``Book`` or          ``ForeignKey(..., on_delete=CASCADE)``
                ``app.Book``)
==============  ==========================  ===============================================

Example: ``book:fk:Book rating:int:1..5 comment:text?``.
"""
import keyword
import re
from dataclasses import dataclass, replace

from django.core.management.base import CommandError
from django.db import models

TYPES = ('char', 'text', 'int', 'float', 'bool', 'date', 'datetime', 'email', 'fk')
ACCESS = {
    'none': 'return False',
    'authenticated': 'return user.is_authenticated',
    'all': 'return True',
}
VALIDATOR_IMPORTS = (('MinValueValidator', 'from django.core.validators import MinValueValidator'),
                     ('MaxValueValidator', 'from django.core.validators import MaxValueValidator'))
_NAME = re.compile(r'^[a-z_][a-z0-9_]*$')
_MODEL = re.compile(r'^([a-z_][a-z0-9_]*\.)?[A-Z][A-Za-z0-9_]*$')
_NUMBER = r'-?(?:0|[1-9][0-9]*)(?:\.[0-9]+)?'  # no leading zeros: 01 is no Python literal
_LENGTH = re.compile(r'^[1-9][0-9]*$')
# Names the generated class (or SdcModel / models.Model) already uses: a field of that name would be lost or break it
_RESERVED = {'id', 'pk', 'objects', 'scope', '_scope', 'render', 'is_authorised', 'get_queryset', 'data_load',
             'sdc_notify'}  # sdc_notify: parameter of SdcModelQuerySet.update()
_RANGE = re.compile(rf'^({_NUMBER})?\.\.({_NUMBER})?$')


@dataclass(frozen=True)
class Field:
    name: str
    type: str
    optional: bool = False
    argument: str | None = None
    related_name: str | None = None

    @property
    def needs_validators(self) -> bool:
        return self.type in ('int', 'float') and self.argument is not None

    def code(self) -> str:
        """The model field line, without indentation."""
        kwargs = []
        if self.type == 'char':
            kwargs.append(f'max_length={self.argument or 255}')
        if self.needs_validators:
            low, high = _RANGE.match(self.argument).groups()
            validators = ([f'MinValueValidator({low})'] if low else []) + ([f'MaxValueValidator({high})'] if high else [])
            kwargs.append(f'validators=[{", ".join(validators)}]')
        if self.type == 'bool':
            kwargs.append('default=False')
        if self.optional and self.type != 'bool':
            kwargs.append('blank=True')
            if self.type not in ('char', 'text', 'email'):
                kwargs.append('null=True')
        if self.type == 'fk':
            if self.related_name:
                kwargs.insert(0, f'related_name="{self.related_name}"')
            return f'{self.name} = models.ForeignKey("{self.argument}", on_delete=models.CASCADE{"".join(", " + k for k in kwargs)})'
        django_type = {'char': 'CharField', 'text': 'TextField', 'int': 'IntegerField', 'float': 'FloatField',
                       'bool': 'BooleanField', 'date': 'DateField', 'datetime': 'DateTimeField',
                       'email': 'EmailField'}[self.type]
        return f'{self.name} = models.{django_type}({", ".join(kwargs)})'


def parse_field(spec: str) -> Field:
    """Parses one ``name:type[?][:argument]`` specification; raises CommandError with the accepted syntax."""
    usage = (f'Invalid field {spec!r}: use name:type[?][:argument] with type one of {", ".join(TYPES)}, '
             'e.g. book:fk:Book, rating:int:1..5, comment:text?')
    parts = spec.strip().split(':', 2)
    if len(parts) < 2:
        raise CommandError(usage)
    name, kind = parts[0].strip(), parts[1].strip()
    argument = parts[2].strip() if len(parts) == 3 and parts[2].strip() else None
    optional = kind.endswith('?')
    kind = kind.rstrip('?')
    if (not _NAME.match(name) or keyword.iskeyword(name) or name in _RESERVED or hasattr(models.Model, name)
            or name.endswith('_') or '__' in name):
        raise CommandError(f'{usage} ({name!r} is not a usable snake_case field name)')
    if kind not in TYPES:
        raise CommandError(usage)
    if kind == 'fk' and (argument is None or not _MODEL.match(argument)):
        raise CommandError(f'{usage} (fk needs the related model, e.g. book:fk:Book or book:fk:library.Book)')
    if kind == 'char' and argument is not None and not _LENGTH.match(argument):
        raise CommandError(f'{usage} (char takes a max length, e.g. title:char:200)')
    if kind in ('int', 'float') and argument is not None:
        match = _RANGE.match(argument)
        if not match or match.groups() == (None, None):
            raise CommandError(f'{usage} ({kind} takes a range min..max, e.g. rating:int:1..5)')
        if kind == 'int' and any('.' in bound for bound in match.groups() if bound):
            raise CommandError(f'{usage} (int ranges need whole numbers)')
        low, high = match.groups()
        if low is not None and high is not None and float(low) > float(high):
            raise CommandError(f'{usage} ({kind} range {argument!r}: min is greater than max)')
    if kind not in ('char', 'int', 'float', 'fk') and argument is not None:
        raise CommandError(f'{usage} ({kind} takes no argument)')
    return Field(name, kind, optional, argument)


def parse_fields(specs) -> list[Field]:
    fields = [parse_field(spec) for spec in specs or ()]
    names = [field.name for field in fields]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise CommandError(f'Duplicate field name(s): {", ".join(duplicates)}')
    # Several foreign keys to the same model clash on the default reverse accessor (<model>_set): name them apart
    targets = [field.argument.rsplit('.', 1)[-1] for field in fields if field.type == 'fk']
    return [replace(field, related_name=f'%(class)s_{field.name}_set')
            if field.type == 'fk' and targets.count(field.argument.rsplit('.', 1)[-1]) > 1 else field
            for field in fields]
