"""Spec for upload_dataset.py's dataset choice: experiments never land in the dataset the submit notebook reads."""

from __future__ import annotations

import pytest

from common.constants import EXPERIMENTS_DATASET_SLUG, KAGGLE_OWNER, SUBMISSION_DATASET_SLUG
from utils.upload_dataset import dataset_metadata, dataset_ref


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
