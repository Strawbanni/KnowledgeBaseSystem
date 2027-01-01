import click
from sqlalchemy import create_engine, select, text

from .extensions import db
from .models import User
from .validation import clean_email, clean_name, clean_password


def register_cli(app):
    @app.cli.command("init-db")
    def init_db():
        """Create the MySQL database and any missing tables. Safe to run again."""
        url = db.engine.url
        quoted = url.database.replace("`", "``")
        server = create_engine(url.set(database=""))
        with server.begin() as conn:
            conn.execute(text(f"CREATE DATABASE IF NOT EXISTS `{quoted}` CHARACTER SET utf8mb4"))
        server.dispose()
        db.create_all()
        click.echo(f"Database '{url.database}' is ready.")

    @app.cli.command("create-admin")
    @click.option("--name", prompt=True)
    @click.option("--email", prompt=True)
    @click.password_option()
    def create_admin(name, email, password):
        """Create an administrator, or promote an existing account."""
        try:
            name, email = clean_name(name), clean_email(email)
            password = clean_password(password)
        except ValueError as error:
            raise click.ClickException(str(error))
        user = db.session.scalar(select(User).where(User.email == email))
        if user is None:
            user = User(email=email)
            db.session.add(user)
        user.name, user.is_admin, user.is_active = name, True, True
        user.set_password(password)
        db.session.commit()
        click.echo(f"{email} is now an administrator.")
