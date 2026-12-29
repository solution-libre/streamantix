"""Tests for converting Subs2Vec CSV embeddings to Word2Vec."""

import bz2

import pytest
from gensim.models import KeyedVectors

from convert_subs2vec import convert


def test_convert_preserves_vectors_and_skips_multiword_keys(tmp_path):
    source = tmp_path / "vectors.csv.bz2"
    destination = tmp_path / "vectors.bin"
    with bz2.open(source, "wt", encoding="utf-8") as stream:
        stream.write("word,0,1\nchat,1,2\nchien,3,4\n\"de chat\",5,6\n")

    assert convert(source, destination) == (2, 1)
    model = KeyedVectors.load_word2vec_format(str(destination), binary=True)
    assert model.index_to_key == ["chat", "chien"]
    assert model["chien"].tolist() == [3.0, 4.0]


@pytest.mark.parametrize(
    "content",
    ["word,0\nchat,nan\n", "word,0\nchat,1\nchat,2\n", "word,0\nchat\n"],
)
def test_convert_rejects_invalid_input(tmp_path, content):
    source = tmp_path / "vectors.csv.bz2"
    destination = tmp_path / "vectors.bin"
    destination.write_bytes(b"existing")
    with bz2.open(source, "wt", encoding="utf-8") as stream:
        stream.write(content)
    with pytest.raises(ValueError):
        convert(source, destination)
    assert destination.read_bytes() == b"existing"


def test_convert_rejects_overwriting_source(tmp_path):
    source = tmp_path / "vectors.csv.bz2"
    with bz2.open(source, "wt", encoding="utf-8") as stream:
        stream.write("word,0\nchat,1\n")
    with pytest.raises(ValueError, match="different files"):
        convert(source, source)
