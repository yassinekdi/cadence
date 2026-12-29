"""Averages checkpoints (one is fine) and exports them to the app's format, on the GPU machine.

  python pick.py OUT.tzf.gz START CKPT [CKPT ...]       START: the folder of the start checkpoint, with config.json and tokenizer/

Also writes OUT.pt, the average: the INT4 training starts from it."""
import json, os, subprocess, sys
from pathlib import Path

PARTS = ("num_encoder_layers", "downsampling_factor", "feedforward_dim", "num_heads", "encoder_dim", "query_head_dim", "value_head_dim", "pos_head_dim", "cnn_module_kernel")


def shape(config):
    """The settings of the model, that the exporter wants inside the checkpoint."""
    c = config["runtime_config"]
    return {**{k: c[k] for k in ("pos_dim", "decoder_dim", "joiner_dim")}, "context_size": c["context"], "blank_id": c["blank"],
            **{k: ",".join(str(c[f"{k}.{i}"]) for i in range(c["n_stacks"])) for k in PARTS}}


def main(out, start, *checkpoints):
    import torch
    out, start, scripts = Path(out), Path(start), Path(os.environ.get("SCRIPTS", "/data/scripts"))
    total = None
    for path in checkpoints:
        model = torch.load(path, map_location="cpu", weights_only=False)["model"]
        total = {k: v.double() if v.is_floating_point() else v for k, v in model.items()} if total is None else {k: total[k] + v if v.is_floating_point() else v for k, v in model.items()}
    model = {k: (v / len(checkpoints)).float() if v.is_floating_point() else v for k, v in total.items()}
    assert all(torch.isfinite(v).all() for v in model.values() if v.is_floating_point()), "a weight is not a number"
    out.parent.mkdir(parents=True, exist_ok=True)
    pt, tzf = out.with_name(out.name.removesuffix(".tzf.gz") + ".pt"), out.with_suffix("")
    torch.save({"model": model, "batch_idx_train": 1000, "cur_epoch": 1, "best_train_epoch": 1, "best_valid_epoch": 1, "best_train_loss": float("inf"), "best_valid_loss": float("inf"),
                **shape(json.loads((start / "config.json").read_text()))}, pt)
    subprocess.run([sys.executable, scripts / "support/export_tzf2.py", pt, start / "tokenizer", tzf, "all=4g64,join=8,dec=8,embed=8"], check=True,
                   env={**os.environ, "V5_LANGS": os.environ.get("V5_LANGS", "fr,de"), "V5_OWN_PIECES": os.environ.get("V5_LANGS", "fr,de"), "V5_TOK_SIZE": "1024"})
    subprocess.run(["gzip", "-9", "-n", "-f", tzf], check=True)
    print(out)


if __name__ == "__main__":
    main(*sys.argv[1:])
