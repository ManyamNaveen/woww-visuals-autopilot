"""Kaggle GPU worker (runs on Kaggle, not locally): animate every job image with LTX-Video 2B distilled.

Input: a Kaggle dataset with jobs.json ([{"id", "image", "prompt", optional "width", "height",
"frames"}]) and the images. Output: /kaggle/working/clips/<id>.mp4 plus report.json.

The model is loaded once for all jobs. The T5 text encoder (bf16, ~9.5 GB) lives on the second
T4 and the video transformer + VAE on the first, so both fit in Kaggle's free 2x T4 (15 GB each).
"""
import glob, json, os, subprocess, sys, time, traceback

T0 = time.time()
os.environ.setdefault("PYTORCH_CUDA_ALLOC_CONF", "expandable_segments:True")
OUT = "/kaggle/working/clips"
REPO = "/kaggle/tmp/ltx"
CONFIG = os.environ.get("LTX_CONFIG", "configs/ltxv-2b-0.9.8-distilled.yaml")
NEGATIVE = "worst quality, inconsistent motion, blurry, jittery, distorted, text, watermark"


def sh(cmd):
    print("+", cmd, flush=True)
    subprocess.run(cmd, shell=True, check=False)


def log(*a):
    print(f"[{round(time.time() - T0)}s]", *a, flush=True)


os.makedirs(OUT, exist_ok=True)
def find_jobs(wait_seconds=600):
    """The job dataset can be mounted a little after the notebook starts (it crashed here on
    Dec 14, 16 and 18 with no jobs.json): wait for it instead of failing at once."""
    deadline = time.time() + wait_seconds
    while True:
        found = sorted(glob.glob("/kaggle/input/**/jobs.json", recursive=True))
        if found:
            return found[0]
        if time.time() > deadline:
            sh("ls -laR /kaggle/input | head -50")
            raise SystemExit("jobs.json never appeared in /kaggle/input")
        log("waiting for the job dataset to be mounted ...")
        time.sleep(15)


DATA = find_jobs()
CHILD = os.environ.get("WORKER_IDS")   # set = this process makes only these clips

if not CHILD:
    sh("nvidia-smi --query-gpu=name,memory.total --format=csv,noheader")
    if not os.path.isdir(REPO):
        sh(f"git clone -q --depth 1 https://github.com/Lightricks/LTX-Video.git {REPO}")
    sh(f"pip install -q -e '{REPO}[inference]' av imageio imageio-ffmpeg sentencepiece 2>&1 | grep -v 'requires\\|incompatible' | tail -2")
    log("setup done")

    # GPU memory leaks from clip to clip: one process used to die with "CUDA out of memory" after
    # ~8 clips (Dec 12 and 17). Each Short's clips now run in a FRESH process (models reload from
    # the disk cache in ~1 min), so memory always starts clean and a crash costs one Short only.
    all_jobs = json.load(open(DATA))
    groups = {}
    for job in all_jobs:
        groups.setdefault(job["id"].split("_")[0], []).append(job["id"])
    merged = {"jobs": {}, "groups": len(groups)}
    for n, (key, ids) in enumerate(groups.items()):
        part = f"/kaggle/working/report_{n}.json"
        log(f"group {key}: {len(ids)} clips")
        # The client ships this same file inside the job dataset (Kaggle may not set __file__).
        code = subprocess.run([sys.executable, os.path.join(os.path.dirname(DATA), "worker.py")],
                              env={**os.environ, "WORKER_IDS": ",".join(ids), "WORKER_REPORT": part}).returncode
        result = json.load(open(part)) if os.path.exists(part) else {"jobs": {}}
        merged["gpus"] = result.get("gpus", merged.get("gpus"))
        for job_id in ids:
            merged["jobs"][job_id] = result["jobs"].get(job_id) or {"ok": False, "error": f"worker exited with code {code}"}
        json.dump(merged, open(f"{OUT}/report.json", "w"))
    merged["total_seconds"] = round(time.time() - T0)
    json.dump(merged, open(f"{OUT}/report.json", "w"))
    log("done", merged)
    sys.exit(0)

sys.path.insert(0, REPO)

import imageio  # noqa: E402
import torch  # noqa: E402
import yaml  # noqa: E402
from huggingface_hub import hf_hub_download  # noqa: E402
from transformers import T5EncoderModel, T5Tokenizer  # noqa: E402
from ltx_video import inference as inf  # noqa: E402
from ltx_video.models.autoencoders.causal_video_autoencoder import CausalVideoAutoencoder  # noqa: E402
from ltx_video.models.transformers.symmetric_patchifier import SymmetricPatchifier  # noqa: E402
from ltx_video.pipelines.pipeline_ltx_video import LTXMultiScalePipeline, LTXVideoPipeline  # noqa: E402
from ltx_video.schedulers.rf import RectifiedFlowScheduler  # noqa: E402
from ltx_video.utils.skip_layer_strategy import SkipLayerStrategy  # noqa: E402

cfg = yaml.safe_load(open(os.path.join(REPO, CONFIG)))
gpus = torch.cuda.device_count()
dev, text_dev = "cuda:0", ("cuda:1" if gpus > 1 else "cpu")

ckpt = hf_hub_download("Lightricks/LTX-Video", cfg["checkpoint_path"])
upscaler_path = hf_hub_download("Lightricks/LTX-Video", cfg["spatial_upscaler_model_path"])
log("weights downloaded")

transformer = inf.create_transformer(ckpt, cfg["precision"]).to(dev).to(torch.float16)  # T4: fast fp16
# The VAE must run in fp32: in fp16 it overflows and decodes pure noise (verified on Kaggle T4).
vae = CausalVideoAutoencoder.from_pretrained(ckpt).to(dev).to(torch.float32)
scheduler = RectifiedFlowScheduler.from_pretrained(ckpt)
tok_src = cfg["text_encoder_model_name_or_path"]
tokenizer = T5Tokenizer.from_pretrained(tok_src, subfolder="tokenizer")
text_encoder = T5EncoderModel.from_pretrained(tok_src, subfolder="text_encoder", torch_dtype=torch.bfloat16).to(text_dev).eval()
from safetensors import safe_open  # noqa: E402
with safe_open(ckpt, framework="pt") as f:
    allowed = json.loads(f.metadata().get("config", "{}")).get("allowed_inference_steps")

base = LTXVideoPipeline(
    tokenizer=tokenizer, text_encoder=None, vae=vae, transformer=transformer, scheduler=scheduler,
    patchifier=SymmetricPatchifier(patch_size=1), prompt_enhancer_image_caption_model=None,
    prompt_enhancer_image_caption_processor=None, prompt_enhancer_llm_model=None,
    prompt_enhancer_llm_tokenizer=None, allowed_inference_steps=allowed,
)
upsampler = inf.create_latent_upsampler(upscaler_path, dev)
pipe = LTXMultiScalePipeline(base, latent_upsampler=upsampler)
log("models loaded", {i: round(torch.cuda.memory_allocated(i) / 2**30, 1) for i in range(gpus)})

run_kwargs = {k: v for k, v in cfg.items() if k in ("downscale_factor", "first_pass", "second_pass", "decode_timestep",
                                                      "decode_noise_scale", "stochastic_sampling")}
src = os.path.dirname(DATA)
wanted = set(CHILD.split(","))
jobs = [job for job in json.load(open(DATA)) if job["id"] in wanted]
REPORT = os.environ["WORKER_REPORT"]
report = {"jobs": {}, "gpus": gpus}


# 1. Encode every prompt now, then free the text encoder: its GPU becomes the decoding GPU.
@torch.no_grad()
def encode(text):
    t = tokenizer([text], padding="max_length", max_length=256, truncation=True, add_special_tokens=True, return_tensors="pt")
    emb = text_encoder(t.input_ids.to(text_dev), attention_mask=t.attention_mask.to(text_dev))[0]
    return emb.to("cpu", torch.float16), t.attention_mask.to("cpu")


NEG = encode(NEGATIVE)
EMB = {job["id"]: encode(job["prompt"]) for job in jobs}
del text_encoder
import gc  # noqa: E402
gc.collect()
torch.cuda.empty_cache()
dec_dev = "cuda:1" if gpus > 1 else dev
log("prompts encoded; decoding on", dec_dev)

# 2. Decode on the free GPU (fp32 VAE needs ~12 GB for a full clip). On a single GPU, park the
#    video model in RAM while decoding instead.
import ltx_video.pipelines.pipeline_ltx_video as _pl  # noqa: E402
_vae_decode = _pl.vae_decode


def _decode_elsewhere(latents, vae_, *args, **kwargs):
    if dec_dev == dev:
        transformer.to("cpu")
    torch.cuda.empty_cache()
    vae_.to(dec_dev)
    if isinstance(kwargs.get("timestep"), torch.Tensor):
        kwargs["timestep"] = kwargs["timestep"].to(dec_dev)
    try:
        return _vae_decode(latents.to(dec_dev), vae_, *args, **kwargs).to(dev)
    finally:
        vae_.to(dev)
        if dec_dev == dev:
            transformer.to(dev)
        torch.cuda.empty_cache()


_pl.vae_decode = _decode_elsewhere


def generate(job, h, w):
    """One clip; returns uint8 frames (F, H, W, 3). Raises if the result is not a real video."""
    gc.collect()
    torch.cuda.empty_cache()
    frames = int(job.get("frames", 97))
    hp, wp = ((h - 1) // 32 + 1) * 32, ((w - 1) // 32 + 1) * 32
    fp = ((frames - 2) // 8 + 1) * 8 + 1
    padding = inf.calculate_padding(h, w, hp, wp)
    image_path = os.path.join(src, job["image"])
    cond = inf.prepare_conditioning([image_path], [1.0], [0], h, w, frames, padding, base)
    pe, pm = EMB[job["id"]]
    images = pipe(
        **run_kwargs, skip_layer_strategy=SkipLayerStrategy.AttentionValues,
        generator=torch.Generator(device=dev).manual_seed(int(job.get("seed", 42))),
        output_type="pt", height=hp, width=wp, num_frames=fp, frame_rate=24,
        prompt=None, negative_prompt=None, prompt_embeds=pe.to(dev), prompt_attention_mask=pm.to(dev),
        negative_prompt_embeds=NEG[0].to(dev), negative_prompt_attention_mask=NEG[1].to(dev),
        conditioning_items=cond, media_items=None, is_video=True, vae_per_channel_normalize=True,
        image_cond_noise_scale=0.15, mixed_precision=False, offload_to_cpu=False, device=dev,
        enhance_prompt=False,
    ).images
    if torch.isnan(images).any():
        raise ValueError("NaN frames")
    l, r, tp, b = padding
    video = images[0, :, :frames, tp:hp - b, l:wp - r].permute(1, 2, 3, 0).float().cpu()
    # Quality guard: the first frame must look like the input image (catches silent noise output).
    ref = inf.load_image_to_tensor_with_resize_and_crop(image_path, h, w)[0, :, 0].permute(1, 2, 0)
    diff = float((video[0] - (ref.float() + 1) / 2).abs().mean())
    if diff > 0.15:
        raise ValueError(f"first frame does not match the image (diff {diff:.2f})")
    return (video.clamp(0, 1).numpy() * 255).astype("uint8"), diff


SIZES = [None, (672, 384)]   # full size first; a smaller size if memory runs out
for job in jobs:
    t = time.time()
    entry = {"ok": False}
    for size in SIZES:
        h, w = size or (int(job.get("height", 832)), int(job.get("width", 480)))
        try:
            video, diff = generate(job, h, w)
            with imageio.get_writer(f"{OUT}/{job['id']}.mp4", fps=24, codec="libx264", quality=8) as writer:
                for frame in video:
                    writer.append_data(frame)
            entry = {"ok": True, "size": f"{w}x{h}", "diff": round(diff, 3)}
            break
        except Exception as error:
            traceback.print_exc()
            entry = {"ok": False, "error": f"{w}x{h}: {str(error)[:200]}"}
        # Free the failed attempt's tensors (outside the except block, so the traceback is gone).
        video = None
        gc.collect()
        torch.cuda.empty_cache()
        if entry["ok"]:
            break
    entry["seconds"] = round(time.time() - t)
    report["jobs"][job["id"]] = entry
    log(job["id"], entry)
    json.dump(report, open(REPORT, "w"))

report["total_seconds"] = round(time.time() - T0)
json.dump(report, open(REPORT, "w"))
log("group done", {k: v["ok"] for k, v in report["jobs"].items()})
