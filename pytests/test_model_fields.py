import pytest
from django.core.management.base import CommandError

from sdc_core.management.commands.init_add.model_fields import parse_field, parse_fields


@pytest.mark.parametrize('spec, code', [
    ('title:char', 'title = models.CharField(max_length=255)'),
    ('title:char?:80', 'title = models.CharField(max_length=80, blank=True)'),
    ('body:text?', 'body = models.TextField(blank=True)'),
    ('rating:int:1..5', 'rating = models.IntegerField(validators=[MinValueValidator(1), MaxValueValidator(5)])'),
    ('age:int?:0..', 'age = models.IntegerField(validators=[MinValueValidator(0)], blank=True, null=True)'),
    ('price:float:..9.5', 'price = models.FloatField(validators=[MaxValueValidator(9.5)])'),
    ('done:bool?', 'done = models.BooleanField(default=False)'),
    ('due:date?', 'due = models.DateField(blank=True, null=True)'),
    ('mail:email', 'mail = models.EmailField()'),
    ('book:fk:library.Book', 'book = models.ForeignKey("library.Book", on_delete=models.CASCADE)'),
    ('book:fk?:Book', 'book = models.ForeignKey("Book", on_delete=models.CASCADE, blank=True, null=True)'),
])
def test_field_code(spec, code):
    assert parse_field(spec).code() == code


@pytest.mark.parametrize('spec', [
    'title', 'Title:char', 'class:char', 'id:int', 'x:huge', 'book:fk', 'book:fk:book', 'n:int:1-5',
    'n:int:..', 'n:int:1.5..2', 't:char:big', 'd:date:2020', 'b:bool:1',
    'n:int:01..5', 't:char:080', 't:char:0', 'n:int:5..1', 'render:char', 'save:int', 'scope:text', 'a__b:int', 'a_:int',
])
def test_invalid_fields_are_rejected(spec):
    with pytest.raises(CommandError, match='name:type'):
        parse_field(spec)


def test_fks_to_one_model_get_related_names():
    author, editor, shelf = parse_fields(['author:fk:auth.User', 'editor:fk?:User', 'shelf:fk:Shelf'])
    assert author.code() == 'author = models.ForeignKey("auth.User", on_delete=models.CASCADE, related_name="%(class)s_author_set")'
    assert editor.code().startswith('editor = models.ForeignKey("User", on_delete=models.CASCADE, related_name="%(class)s_editor_set",')
    assert shelf.code() == 'shelf = models.ForeignKey("Shelf", on_delete=models.CASCADE)'


def test_duplicate_names_are_rejected():
    with pytest.raises(CommandError, match='Duplicate field name'):
        parse_fields(['a:int', 'a:text'])
