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
from dataclasses import dataclass

from django.core.management.base import CommandError

TYPES = ('char', 'text', 'int', 'float', 'bool', 'date', 'datetime', 'email', 'fk')
ACCESS = {
    'none': 'return False',
    'authenticated': 'return user.is_authenticated',
    'all': 'return True',
}
VALIDATOR_IMPORT = 'from django.core.validators import MaxValueValidator, MinValueValidator'
_NAME = re.compile(r'^[a-z_][a-z0-9_]*$')
_MODEL = re.compile(r'^([a-z_][a-z0-9_]*\.)?[A-Z][A-Za-z0-9_]*$')
_NUMBER = r'-?\d+(?:\.\d+)?'
_RANGE = re.compile(rf'^({_NUMBER})?\.\.({_NUMBER})?$')


@dataclass(frozen=True)
class Field:
    name: str
    type: str
    optional: bool = False
    argument: str | None = None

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
    if not _NAME.match(name) or keyword.iskeyword(name) or name in ('id', 'pk', 'objects'):
        raise CommandError(f'{usage} ({name!r} is not a usable snake_case field name)')
    if kind not in TYPES:
        raise CommandError(usage)
    if kind == 'fk' and (argument is None or not _MODEL.match(argument)):
        raise CommandError(f'{usage} (fk needs the related model, e.g. book:fk:Book or book:fk:library.Book)')
    if kind == 'char' and argument is not None and not argument.isdigit():
        raise CommandError(f'{usage} (char takes a max length, e.g. title:char:200)')
    if kind in ('int', 'float') and argument is not None:
        match = _RANGE.match(argument)
        if not match or match.groups() == (None, None):
            raise CommandError(f'{usage} ({kind} takes a range min..max, e.g. rating:int:1..5)')
        if kind == 'int' and any('.' in bound for bound in match.groups() if bound):
            raise CommandError(f'{usage} (int ranges need whole numbers)')
    if kind not in ('char', 'int', 'float', 'fk') and argument is not None:
        raise CommandError(f'{usage} ({kind} takes no argument)')
    return Field(name, kind, optional, argument)


def parse_fields(specs) -> list[Field]:
    fields = [parse_field(spec) for spec in specs or ()]
    names = [field.name for field in fields]
    duplicates = sorted({name for name in names if names.count(name) > 1})
    if duplicates:
        raise CommandError(f'Duplicate field name(s): {", ".join(duplicates)}')
    return fields
