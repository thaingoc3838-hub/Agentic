def main():
    """Thử pipeline đầy đủ với ảnh mẫu. Không tải lên Drive."""
    from workflow import run_pipeline
    from schemas import Status

    job = run_pipeline("data/samples/tho02.png", upload_drive=False)
    if job.status == Status.FAILED:
        raise RuntimeError(job.errors)
    print(job.stop_reason, job.best_round, job.rhythm_detail)


if __name__ == "__main__":
    main()
