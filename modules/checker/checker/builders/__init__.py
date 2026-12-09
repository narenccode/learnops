"""Builders of the B2 course model (FR-C-01): the package builder is here; the `.mbz` builder follows."""

from .package import BuiltModel, PackageInvalid, build_package_model

__all__ = ["BuiltModel", "PackageInvalid", "build_package_model"]
