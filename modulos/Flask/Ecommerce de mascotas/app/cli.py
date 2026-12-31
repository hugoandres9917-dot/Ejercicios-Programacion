#cli.py

import click
from flask import Flask
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash
from .extensions import db
from .models import User


def register_commands(app: Flask) -> None:
    @app.cli.command("create-admin")
    @click.option("--email", required=True, help="Correo electrónico del administrador")
    @click.option("--password", required=True, help="Contraseña del administrador")
    @click.option("--name", default="Admin", show_default=True, help="Nombre del administrador")
    def create_admin(email: str, password: str, name: str) -> None:
        """Crea el primer usuario con rol 'admin' desde la CLI de Flask."""
        normalized_email = email.strip().lower()
        cleaned_name = name.strip()

        if not normalized_email or not cleaned_name or not password:
            click.echo("Error: name, email y password no pueden estar vacíos.", err=True)
            raise SystemExit(1)

        existing_user = User.query.filter_by(email=normalized_email).first()
        if existing_user:
            click.echo(f"Ya existe un usuario con el correo '{normalized_email}'.")
            return

        admin_user = User(
            name=cleaned_name,
            email=normalized_email,
            password_hash=generate_password_hash(password),
            role="admin",
            is_active=True,
        )

        db.session.add(admin_user)
        try:
            db.session.commit()
        except IntegrityError:
            db.session.rollback()
            click.echo("Error: no se pudo crear el administrador por conflicto de datos.", err=True)
            raise SystemExit(1)

        click.echo(f"Administrador '{normalized_email}' creado correctamente.")