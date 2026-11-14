"""Offline ingestion keeps the original like an API upload does (copy + registry row)."""

from unittest.mock import patch

from ai_learning_project.ingestion import pipeline


def test_process_folder_copies_the_file_and_registers_it(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    (source / "Policy.pdf").write_bytes(b"pdf")
    with (
        patch.object(pipeline, "process_file"),
        patch.object(pipeline, "UPLOADS_DIR", tmp_path / "uploads"),
        patch.object(pipeline, "documents") as documents,
    ):
        documents.get_by_name.return_value = None
        pipeline.process_folder(None, None, str(source), output_dir=tmp_path / "out")

    doc_id, name, file_name, doc_type, path, groups = documents.insert.call_args.args
    assert (name, file_name, doc_type, groups) == ("Policy", "Policy.pdf", "document", None)
    assert path == str(tmp_path / "uploads" / doc_id / "Policy.pdf")
    assert (tmp_path / "uploads" / doc_id / "Policy.pdf").read_bytes() == b"pdf"
    finished = documents.finish.call_args.args
    assert finished[:3] == (doc_id, "done", None)
    assert isinstance(finished[3], float)


def test_already_registered_name_is_not_copied_again(tmp_path):
    source = tmp_path / "in"
    source.mkdir()
    (source / "Policy.pdf").write_bytes(b"pdf")
    with (
        patch.object(pipeline, "process_file"),
        patch.object(pipeline, "UPLOADS_DIR", tmp_path / "uploads"),
        patch.object(pipeline, "documents") as documents,
    ):
        documents.get_by_name.return_value = {"id": "x"}
        pipeline.process_folder(None, None, str(source), output_dir=tmp_path / "out")

    documents.insert.assert_not_called()
    assert not (tmp_path / "uploads").exists()
