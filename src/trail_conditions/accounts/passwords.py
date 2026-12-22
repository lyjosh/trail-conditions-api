"""Password storage using the Argon2id library's maintained defaults."""

from argon2 import PasswordHasher

hasher = PasswordHasher()
