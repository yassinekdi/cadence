"""Makes a corrected copy of TinyASR's published training scripts (step3.md, section 1). The originals are never changed.

  python trainer.py ORIGINAL COPY      ORIGINAL: the folder train/ of the published scripts, at REVISION

Every correction must find its text exactly once: if the scripts change, this stops instead of training something else."""
import shutil, sys
from pathlib import Path

REVISION = "7a22af6ecb5b28aab96afb92be6b528b079a4d7d"
RECIPE = "zipformer_v9a/"

CHECKS = '''        if (params.batch_idx_train % params.valid_interval == 0 or batch_idx == 0) and not params.print_diagnostics:
            # Cadence: the error on each small set, and a file that cad train reads
            found = {}
            for check_name, check_dl in valid_dl.items():
                valid_info = compute_validation_loss(params=params, model=model, sp=sp, valid_dl=check_dl, world_size=world_size)
                found[check_name] = float(valid_info["loss"] / valid_info["frames"])
                logging.info(f"validation {check_name}: {valid_info}")
            model.train()
            cadence_note(params, checks=found, memory_mb=torch.cuda.max_memory_allocated() // 1000000)
'''
NOTE = '''def cadence_note(params, **what):
    import json
    with open(f"{params.exp_dir}/progress.jsonl", "a") as f:
        f.write(json.dumps({"step": params.batch_idx_train, "time": time.time(), **what}) + "\\n")


def train_one_epoch('''


def between(text, start, end):
    """The text from start up to end, which is not included."""
    assert text.count(start) == 1, start
    a = text.index(start)
    return text[a:text.index(end, a)]


def fixes(text):
    """{file: [(old, new)]}. text: reads a file of the original."""
    train = text(RECIPE + "train.py")
    return {
        RECIPE + "train.py": [
            ('"valid_interval": 3000,', '"valid_interval": int(os.environ.get("CADENCE_EVERY", 3000)),'),
            (between(train, "        if batch_idx % params.valid_interval == 0", '    loss_value = tot_loss["loss"] / tot_loss["frames"]\n    params.train_loss'), CHECKS + "\n"),
            ("def train_one_epoch(", NOTE),
            ("            if tb_writer is not None:\n                tb_writer.add_scalar(\n                    \"train/learning_rate\"",
             "            cadence_note(params, loss=float(tot_loss[\"loss\"] / tot_loss[\"frames\"]), lr=cur_lr)\n"
             "            if tb_writer is not None:\n                tb_writer.add_scalar(\n                    \"train/learning_rate\""),
            ("    valid_dl = librispeech.valid_dataloaders(valid_cuts)\n",
             "    from lhotse import CutSet as _Cuts\n"
             "    valid_dl = {n: librispeech.valid_dataloaders(_Cuts.from_file(f).to_eager()) for n, f in __import__('json').loads(os.environ['CADENCE_CHECKS']).items()}\n")],
        RECIPE + "asr_datamodule.py": [
            ("CutMix(cuts=cuts_musan, p=0.5, snr=(10, 20), preserve_id=True)",
             'CutMix(cuts=cuts_musan, p=0.5, snr=tuple(float(x) for x in __import__("os").environ.get("CADENCE_SNR", "10,20").split(",")), preserve_id=True)')],
        # The two exporters, as corrected during the free check of step3.md: a missing import, and TZF5 as in the app
        "support/export_tzf2.py": [
            ('    text = lang_settings(langs, cfg, tok_dir)\n', '    cfg["first_block_all"] = 0\n    text = lang_settings(langs, cfg, tok_dir)\n'),
            ('else b"TZF3")', 'else b"TZF5")')],
        "support/export_tzf.py": [("\nimport struct\n", "\nimport os\nimport struct\n")]}


def main(original, copy):
    original, copy = Path(original), Path(copy)
    missing = [f for f in ("run.py", "checkpoint.py", *(RECIPE + f for f in ("train.py", "zipformer.py", "v9_data.py"))) if not (original / f).exists()]
    if missing:
        raise SystemExit(f"Not in {original}: {', '.join(missing)}")
    if copy.exists():
        raise SystemExit(f"{copy} exists already")
    shutil.copytree(original, copy)
    for name, changes in fixes(lambda f: (original / f).read_text()).items():
        path, text = copy / name, (original / name).read_text()
        for old, new in changes:
            if text.count(old) != 1:
                raise SystemExit(f"{name}: found {text.count(old)} times instead of once: {old[:80]!r}")
            text = text.replace(old, new)
        path.write_text(text)
    for path in copy.rglob("*.py"):
        compile(path.read_text(), str(path), "exec")
    print(f"Corrected copy in {copy}")


if __name__ == "__main__":
    main(*sys.argv[1:3])
