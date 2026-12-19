"""Helpers so a migration can be re-applied safely when part of its schema already exists in the database
(for example after a manual/partial apply). The migration state is always updated; the SQL step is skipped
only for objects that are already present."""
from django.db import migrations
from django.db.migrations.operations.base import Operation


def _table_exists(connection, table):
    with connection.cursor() as cursor:
        return table in connection.introspection.table_names(cursor)


def _column_exists(connection, table, column):
    if not _table_exists(connection, table):
        return False
    with connection.cursor() as cursor:
        return column in {c.name for c in connection.introspection.get_table_description(cursor, table)}


def _constraint_exists(connection, table, name):
    if not _table_exists(connection, table):
        return False
    with connection.cursor() as cursor:
        return name in connection.introspection.get_constraints(cursor, table)


class IfMissing(Operation):
    """Wrap CreateModel / AddField / AddConstraint and skip the database step if the object already exists."""

    reversible = True
    reduces_to_sql = True
    atomic = True

    def __init__(self, operation):
        self.operation = operation

    def deconstruct(self):
        return (self.__class__.__name__, [self.operation], {})

    def state_forwards(self, app_label, state):
        self.operation.state_forwards(app_label, state)

    def _present(self, app_label, schema_editor, from_state, to_state):
        connection, op = schema_editor.connection, self.operation
        if isinstance(op, migrations.CreateModel):
            model = to_state.apps.get_model(app_label, op.name)
            return _table_exists(connection, model._meta.db_table)
        if isinstance(op, migrations.AddField):
            model = to_state.apps.get_model(app_label, op.model_name)
            column = model._meta.get_field(op.name).column
            return _column_exists(connection, model._meta.db_table, column)
        if isinstance(op, migrations.AddConstraint):
            model = to_state.apps.get_model(app_label, op.model_name)
            return _constraint_exists(connection, model._meta.db_table, op.constraint.name)
        return False

    def database_forwards(self, app_label, schema_editor, from_state, to_state):
        if not self._present(app_label, schema_editor, from_state, to_state):
            self.operation.database_forwards(app_label, schema_editor, from_state, to_state)

    def database_backwards(self, app_label, schema_editor, from_state, to_state):
        self.operation.database_backwards(app_label, schema_editor, from_state, to_state)

    def describe(self):
        return f"{self.operation.describe()} (skipped if it already exists)"
