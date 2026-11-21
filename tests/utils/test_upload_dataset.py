"""Spec for upload_dataset.py's dataset choice: experiments never land in the dataset the submit notebook reads."""

from __future__ import annotations

from pathlib import Path

import pytest

from common.constants import EXPERIMENTS_DATASET_SLUG, KAGGLE_OWNER, SUBMISSION_DATASET_SLUG
from utils.upload_dataset import bundle_folders, dataset_metadata, dataset_ref


def test_default_is_the_submission_dataset():
    assert dataset_ref() == f"{KAGGLE_OWNER}/{SUBMISSION_DATASET_SLUG}"


def test_experiments_go_to_their_own_dataset():
    assert dataset_ref("experiments") == f"{KAGGLE_OWNER}/{EXPERIMENTS_DATASET_SLUG}"
    assert dataset_ref("experiments") != dataset_ref("submission")


@pytest.mark.parametrize("kind", ["submission", "experiments"])
def test_metadata_is_valid_for_kaggle(kind):
    meta = dataset_metadata(kind)
    assert meta["id"] == dataset_ref(kind)
    assert 6 <= len(meta["title"]) <= 50
    assert meta["licenses"]


def test_unknown_kind_raises():
    with pytest.raises(KeyError):
        dataset_ref("public")


# ---- several bundles in one dataset (probe sessions: parent + variant in one debug run) ---------------------------
def test_one_bundle_goes_to_the_dataset_root():
    assert bundle_folders([Path("experiments/variants/v5")], "experiments") == {Path("experiments/variants/v5"): ""}


def test_several_bundles_get_one_folder_each_named_after_the_variant():
    srcs = [Path("experiments/variants/v4c"), Path("experiments/variants/v5")]
    assert bundle_folders(srcs, "experiments") == {srcs[0]: "v4c", srcs[1]: "v5"}


def test_several_bundles_never_go_to_the_submission_dataset():
    with pytest.raises(ValueError, match="experiments"):
        bundle_folders([Path("a/v4c"), Path("b/v5")], "submission")


def test_bundle_names_must_be_unique():
    with pytest.raises(ValueError, match="unique"):
        bundle_folders([Path("a/v5"), Path("b/v5")], "experiments")
