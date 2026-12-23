"""Re-voice a render with ACE-Step 1.5 (cover mode), so a synth guqin takes on the colour of recorded music. Runs on a CPU with 15 GB of memory.
python tools/timbre.py ACE_STEP_REPO in.wav out.wav [--keep .3] [--seed 7] [--caption '...']
ACE_STEP_REPO is a clone of github.com/ace-step/ACE-Step-1.5 with its weights in checkpoints/; run this with the Python that has its dependencies.
--keep is how much of the input stays: at .3 the notes stay in place, below about .2 notes go missing or move."""
import sys,os,gc,argparse
CAPTION='Solo guqin, ancient Chinese seven-string zither, close microphone recording, silk strings, warm woody resonance, finger slides, vibrato, sparse, meditative, instrumental, no drums, no other instruments'
def load(repo):
    import torch
    sys.path.insert(0,repo);os.chdir(repo)
    from acestep.handler import AceStepHandler
    h=AceStepHandler();msg,ok=h.initialize_service(repo,'acestep-v15-turbo',device='cpu')
    if not ok:raise SystemExit(msg)
    # it loads as float32 on a CPU, which runs out of memory while generating; the VAE stays float32
    h.dtype=torch.bfloat16;h.model.to(h.dtype);h.text_encoder.to(h.dtype);h.silence_latent=h.silence_latent.to(h.dtype);gc.collect()
    return h
def revoice(h,src,out,keep=.3,seed=7,caption=CAPTION):
    import soundfile as sf
    from acestep.constants import TASK_INSTRUCTIONS
    r=h.generate_music(captions=caption,lyrics='[Instrumental]',vocal_language='unknown',inference_steps=8,shift=3.,use_random_seed=False,seed=seed,src_audio=src,audio_duration=sf.info(src).duration,batch_size=1,task_type='cover',instruction=TASK_INSTRUCTIONS['cover'],audio_cover_strength=1.,cover_noise_strength=keep)
    if not r.get('success'):raise SystemExit(r.get('error') or r.get('status_message'))
    a=r['audios'][0];sf.write(out,a['tensor'].float().numpy().T,a['sample_rate'])
if __name__=='__main__':
    A=argparse.ArgumentParser();A.add_argument('repo');A.add_argument('src');A.add_argument('out');A.add_argument('--keep',type=float,default=.3);A.add_argument('--seed',type=int,default=7);A.add_argument('--caption',default=CAPTION);a=A.parse_args()
    src,out=os.path.abspath(a.src),os.path.abspath(a.out);revoice(load(os.path.abspath(a.repo)),src,out,a.keep,a.seed,a.caption)
