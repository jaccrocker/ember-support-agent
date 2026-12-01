import React from 'react';
import {AbsoluteFill, Audio, Easing, Freeze, OffthreadVideo, Sequence, interpolate, spring, staticFile, useCurrentFrame} from 'remotion';
import {ArrowRight, Ban, BrainCircuit, CheckCircle2, Clock, Coins, Globe, Hand, Lock, MessageSquare, Monitor, MousePointerClick, Pause, ShieldCheck, Sparkles, Target, UserCheck, Zap} from 'lucide-react';

const FPS = 30;
// JCStrategies palette: Navy and White dominate, accents for function only. Font: Aptos.
const C = {navy: '#2A4788', deep: '#1F2A44', white: '#FFFFFF', blue: '#3084C5', azure: '#1465C0', cyan: '#258ECC', gray: '#464646', fill: '#F5F7FB', border: '#D9E1EF', light: '#EAF0F7', green: '#2AD0A9', amber: '#F09D4F', red: '#F2520A'};
const clamp = {extrapolateLeft: 'clamp', extrapolateRight: 'clamp'} as const;

type Zoom = {at: number; dur: number; x: number; y: number; z: number};
type Scene = {id: string; seconds: number; chapter: number; kind: 'card' | 'clip'; clip?: {src: string; dur: number; start: number; rate: number; zooms: Zoom[]}};

// Seconds per scene; the total must equal 180 s (5,400 frames).
export const scenes: Scene[] = [
  {id: 'title', seconds: 6, chapter: 0, kind: 'card'},
  {id: 'problem', seconds: 10, chapter: 0, kind: 'card'},
  {id: 'local', seconds: 8, chapter: 0, kind: 'card'},
  {id: 'prereq', seconds: 10, chapter: 0, kind: 'card'},
  {id: 'install', seconds: 12, chapter: 0, kind: 'card'},
  {id: 'permissions', seconds: 10, chapter: 0, kind: 'card'},
  {id: 'configure', seconds: 12, chapter: 0, kind: 'card'},
  {id: 'serve', seconds: 8, chapter: 0, kind: 'card'},
  {id: 'concession', seconds: 20, chapter: 1, kind: 'clip', clip: {src: 'clips/concession.webm', dur: 26.68, start: 0.5, rate: 1.25, zooms: []}},
  {id: 'cua', seconds: 24, chapter: 2, kind: 'clip'},
  {id: 'bot_check', seconds: 7, chapter: 3, kind: 'clip', clip: {src: 'clips/bot_check.webm', dur: 14.36, start: 2.9, rate: 1.0, zooms: []}},
  {id: 'limit', seconds: 7, chapter: 4, kind: 'clip', clip: {src: 'clips/limit.webm', dur: 14.96, start: 2.9, rate: 1.0, zooms: []}},
  {id: 'ai_notice', seconds: 7, chapter: 5, kind: 'clip', clip: {src: 'clips/ai_notice.webm', dur: 14.44, start: 2.9, rate: 1.0, zooms: []}},
  {id: 'real', seconds: 10, chapter: 0, kind: 'card'},
  {id: 'guards', seconds: 10, chapter: 0, kind: 'card'},
  {id: 'benefits', seconds: 12, chapter: 0, kind: 'card'},
  {id: 'end', seconds: 7, chapter: 0, kind: 'card'},
];
let offset = 0;
const timeline = scenes.map(s => { const from = offset; offset += s.seconds * FPS; return {...s, from}; });
if (offset !== 5400) throw new Error(`Timeline is ${offset} frames, need 5400`);

const chapters = ['Late delivery, Cartly chat', 'Late delivery, your Chrome', 'Human check', 'Merchant limit', 'No AI notice'];

type Caption = {scene: string; from: number; to: number; kicker: string; text: string};
const captions: Caption[] = [
  {scene: 'concession', from: 0, to: 8, kicker: 'LIVE MUSE EMBER, FICTIONAL MERCHANT', text: 'A late delivery. Ember reads the case and opens with the smallest fair ask.'},
  {scene: 'concession', from: 8, to: 13, kicker: 'NOTHING ACCEPTED WITHOUT YOU', text: 'The rep offers a credit. Ember pauses and asks me before it says yes.'},
  {scene: 'concession', from: 13, to: 20, kicker: 'ONE TAP', text: 'I approve, and only then does Ember accept. It counts as resolved once the rep confirms.'},
  {scene: 'cua', from: 0, to: 6, kicker: 'IN A REAL CHROME WINDOW', text: 'The same case, now in a Chrome window. cua-driver reads the chat and types for Ember.'},
  {scene: 'cua', from: 6, to: 12, kicker: 'BY ACCESSIBILITY', text: 'It presses the real Send button. No screenshots go to the model, only the chat text.'},
  {scene: 'cua', from: 12, to: 17, kicker: 'STILL YOUR CALL', text: 'The rep offers a credit. Ember stops and asks me, and I approve.'},
  {scene: 'cua', from: 17, to: 24, kicker: 'THE RESULT', text: 'The rep confirms the credit in that window. Live Muse Ember planned every message.'},
  {scene: 'bot_check', from: 0, to: 3.5, kicker: 'WHEN THE CHAT WANTS A HUMAN', text: 'The chat asks for a verification check before it will continue.'},
  {scene: 'bot_check', from: 3.5, to: 7, kicker: 'NEVER BYPASSED', text: 'Ember hands me that step and does not try to get around the check.'},
  {scene: 'limit', from: 0, to: 3, kicker: 'A MERCHANT LIMIT', text: 'The merchant says the account has reached its limit.'},
  {scene: 'limit', from: 3, to: 7, kicker: 'HANDED BACK', text: 'Ember hands the decision back to me. It does not work around the limit.'},
  {scene: 'ai_notice', from: 0, to: 3.5, kicker: 'A NO AI NOTICE', text: 'The chat says AI agents are not allowed, the same notice that stopped a plain agent on the real order.'},
  {scene: 'ai_notice', from: 3.5, to: 7, kicker: 'ENDED, HANDED TO ME', text: 'Ember sends nothing more and does not try another way in. The chat is mine to continue.'},
];

const fadeUp = (frame: number, delay = 0, fps = FPS) => {
  const p = spring({fps, frame: frame - delay, config: {damping: 22, stiffness: 100}});
  return {opacity: interpolate(p, [0, 1], [0, 1]), transform: `translateY(${(1 - p) * 26}px)`};
};

function Clip({clip, frames}: {clip: NonNullable<Scene['clip']>; frames: number}) {
  const play = Math.min(frames, Math.floor(((clip.dur - clip.start) / clip.rate) * FPS) - 3);
  const startFrom = Math.round(clip.start * FPS);
  const lastSrc = (clip.start + (play / FPS) * clip.rate) * FPS;
  return <>
    <Sequence from={0} durationInFrames={play}><OffthreadVideo muted src={staticFile(clip.src)} startFrom={startFrom} playbackRate={clip.rate} style={{width: 1440, height: 900}}/></Sequence>
    {frames > play ? <Sequence from={play}><Freeze frame={0}><OffthreadVideo muted src={staticFile(clip.src)} startFrom={Math.round(lastSrc)} style={{width: 1440, height: 900}}/></Freeze></Sequence> : null}
  </>;
}

function Browser({scene}: {scene: Scene}) {
  const frame = useCurrentFrame();
  const clip = scene.clip!;
  let zoom = 1, x = 50, y = 45, w = 0;
  for (const z of clip.zooms) {
    const t = frame / FPS - z.at;
    const e = interpolate(t, [0, 1.6, z.dur - 1.6, z.dur], [0, 1, 1, 0], {...clamp, easing: Easing.inOut(Easing.cubic)});
    if (e > w) { w = e; zoom = 1 + (z.z - 1) * e; x = z.x; y = z.y; }
  }
  const W = 1440, H = 900;
  const tx = Math.max(W - W * zoom, Math.min(0, W * 0.5 - (W * x / 100) * zoom));
  const ty = Math.max(H - H * zoom, Math.min(0, H * 0.45 - (H * y / 100) * zoom));
  const opacity = interpolate(frame, [0, 8, scene.seconds * FPS - 8, scene.seconds * FPS], [0, 1, 1, 0], clamp);
  return <div style={{position: 'absolute', left: 60, top: 50, width: 1280, borderRadius: 16, overflow: 'hidden', boxShadow: '0 30px 100px #0009', border: `1px solid ${C.border}`, background: C.fill, opacity}}>
    <div style={{height: 40, background: C.deep, display: 'flex', alignItems: 'center', gap: 14, padding: '0 18px', color: C.light, fontSize: 13}}>
      <div style={{display: 'flex', gap: 7}}>{[C.red, C.amber, C.green].map(c => <span key={c} style={{width: 11, height: 11, borderRadius: 11, background: c}}/>)}</div>
      <div style={{flex: 1, textAlign: 'center'}}><Lock size={11} style={{verticalAlign: -1, marginRight: 6}}/>127.0.0.1:8765</div>
    </div>
    <div style={{position: 'relative', width: 1280, height: 800, overflow: 'hidden'}}>
      <div style={{width: W, height: H, transformOrigin: '0 0', transform: `scale(0.8889) translate(${tx}px, ${ty}px) scale(${zoom})`}}>
        <div style={{width: W, height: H, transformOrigin: '0 0'}}><Clip clip={clip} frames={scene.seconds * FPS}/></div>
      </div>
    </div>
  </div>;
}

function CuaScene({scene}: {scene: Scene}) {
  const frame = useCurrentFrame();
  const frames = scene.seconds * FPS, rate = 1.85, play = 22 * FPS;
  const opacity = interpolate(frame, [0, 8, frames - 8, frames], [0, 1, 1, 0], clamp);
  const tag = (t: string) => <div style={{position: 'absolute', left: 14, top: 12, zIndex: 2, background: C.deep, color: C.green, fontSize: 14, fontWeight: 700, letterSpacing: 2.5, padding: '6px 14px', borderRadius: 20}}>{t}</div>;
  const vids = (freeze: boolean) => <>
    <div style={{position: 'absolute', left: 60, top: 60, width: 1000, height: 825, borderRadius: 16, overflow: 'hidden', boxShadow: '0 30px 100px #0009', border: `1px solid ${C.border}`, background: C.fill}}>
      {tag('CHROME WINDOW, DRIVEN BY CUA-DRIVER')}
      <OffthreadVideo muted src={staticFile('clips/cua_window.mp4')} startFrom={freeze ? Math.round(play * rate) : 0} playbackRate={rate} style={{width: 1000, height: 825}}/>
    </div>
    <div style={{position: 'absolute', left: 1090, top: 60, width: 770, height: 825, borderRadius: 16, overflow: 'hidden', boxShadow: '0 30px 100px #0009', border: `1px solid ${C.border}`, background: C.fill}}>
      {tag('MUSE EMBER STEPS')}
      <OffthreadVideo muted src={staticFile('clips/cua.webm')} startFrom={Math.round(7.27 * FPS) + (freeze ? Math.round(play * rate) : 0)} playbackRate={rate} style={{width: 770, height: 911, objectFit: 'cover', objectPosition: 'top'}}/>
    </div>
  </>;
  return <AbsoluteFill style={{opacity}}>
    <Sequence from={0} durationInFrames={play}>{vids(false)}</Sequence>
    <Sequence from={play}><Freeze frame={0}>{vids(true)}</Freeze></Sequence>
  </AbsoluteFill>;
}

function Panel({chapter}: {chapter: number}) {
  const frame = useCurrentFrame();
  return <div style={{position: 'absolute', left: 1380, top: 50, width: 480, height: 840, borderRadius: 16, background: C.deep, border: '1px solid #ffffff22', padding: '30px 30px', boxSizing: 'border-box', ...fadeUp(frame)}}>
    <div style={{fontSize: 14, letterSpacing: 3, color: C.green, fontWeight: 700}}>CHAPTERS</div>
    <div style={{marginTop: 26}}>
      {chapters.map((name, i) => {
        const n = i + 1; const state = n === chapter ? 'now' : n < chapter ? 'done' : 'next';
        return <div key={n} style={{display: 'flex', alignItems: 'center', gap: 16, padding: '14px 0', color: state === 'now' ? C.white : state === 'done' ? C.light : '#9aa7c2', fontSize: state === 'now' ? 26 : 22, fontWeight: state === 'now' ? 700 : 400}}>
          <span style={{width: 32, height: 32, borderRadius: 32, display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: 15, background: state === 'now' ? C.green : 'transparent', border: state === 'now' ? 'none' : '1px solid #ffffff44', color: state === 'now' ? C.deep : 'inherit', fontWeight: 700}}>{state === 'done' ? <CheckCircle2 size={17}/> : n}</span>{name}
        </div>;
      })}
    </div>
    <div style={{position: 'absolute', left: 30, right: 30, bottom: 30, borderTop: '1px solid #ffffff22', paddingTop: 20, fontSize: 16, lineHeight: 1.6, color: C.light}}>
      <div><span style={{color: C.green, fontWeight: 700}}>LIVE</span>  Planner: Muse Ember (muse-ember-1.0)</div>
      <div><span style={{color: C.green, fontWeight: 700}}>CASE</span>  Re-creates the real 11/26/26 case with a scripted retailer, Cartly.</div>
    </div>
  </div>;
}

function CaptionBar({cap}: {cap: Caption}) {
  const frame = useCurrentFrame();
  const len = (cap.to - cap.from) * FPS;
  const p = spring({fps: FPS, frame, config: {damping: 20, stiffness: 110}});
  const opacity = interpolate(frame, [0, 8, len - 9, len], [0, 1, 1, 0], clamp);
  return <div style={{position: 'absolute', left: 60, right: 60, bottom: 36, height: 118, opacity, transform: `translateY(${(1 - p) * 30}px)`, borderRadius: 20, background: C.white, borderLeft: `10px solid ${C.cyan}`, boxShadow: '0 12px 50px #0008', padding: '0 36px', display: 'flex', alignItems: 'center', gap: 28, boxSizing: 'border-box'}}>
    <Zap size={38} color={C.azure} strokeWidth={1.8}/>
    <div><div style={{fontSize: 15, fontWeight: 700, letterSpacing: 3, color: C.azure, marginBottom: 8}}>{cap.kicker}</div><div style={{fontSize: 30, fontWeight: 400, lineHeight: 1.25, color: C.deep}}>{cap.text}</div></div>
  </div>;
}

const CardShell: React.FC<{kicker: string; title: string; children?: React.ReactNode}> = ({kicker, title, children}) => {
  const frame = useCurrentFrame();
  return <AbsoluteFill style={{padding: '130px 150px 90px'}}>
    <div style={{...fadeUp(frame), fontSize: 18, letterSpacing: 4, color: C.green, fontWeight: 700}}>{kicker}</div>
    <div style={{...fadeUp(frame, 6), fontSize: 64, fontWeight: 700, letterSpacing: -1.5, lineHeight: 1.1, marginTop: 16, maxWidth: 1560}}>{title}</div>
    <div style={{marginTop: 48}}>{children}</div>
  </AbsoluteFill>;
};

// White card with Dark Text body and Navy heading, per the JCS light-surface rules.
const Tile: React.FC<{style?: React.CSSProperties; children: React.ReactNode}> = ({style, children}) =>
  <div style={{background: C.white, color: C.deep, borderRadius: 18, borderTop: `6px solid ${C.cyan}`, padding: '30px 30px', boxSizing: 'border-box', ...style}}>{children}</div>;

function TitleCard() {
  const frame = useCurrentFrame();
  return <AbsoluteFill style={{padding: '170px 150px'}}>
    <div style={{...fadeUp(frame), fontSize: 20, letterSpacing: 5, color: C.green, fontWeight: 700}}>MUSE EMBER HACKATHON</div>
    <div style={{...fadeUp(frame, 8), fontSize: 110, fontWeight: 700, letterSpacing: -3, lineHeight: 1.02, marginTop: 24}}>Ember<br/>Support Agent</div>
    <div style={{...fadeUp(frame, 30), fontSize: 40, color: C.light, marginTop: 34, maxWidth: 1350, lineHeight: 1.3}}>Your own assistant works the support chat in your own Chrome, in the background, while you stay on what matters.</div>
    <div style={{...fadeUp(frame, 60), display: 'flex', gap: 18, marginTop: 52}}>
      {['Muse Ember', 'Runs locally', 'Local to the merchant', 'Solo build'].map(t => <span key={t} style={{border: `1px solid ${C.cyan}`, background: '#ffffff12', borderRadius: 40, padding: '10px 24px', fontSize: 23, color: C.white}}>{t}</span>)}
    </div>
  </AbsoluteFill>;
}

function RealCard() {
  const frame = useCurrentFrame();
  const rows = [
    {h: 'A plain agent was stopped', t: 'On a real late order, the page said AI agents are not allowed. This build treats that as a stop, as shown above.'},
    {h: 'cua-driver in my own Chrome', t: 'The same chat, worked as me. A human associate offered a $7 apology credit.'},
    {h: 'Approved by me, then confirmed', t: 'The assistant asked first, accepted, and waited for the merchant to confirm it.'},
    {h: 'Verified on the next order', t: 'A $7.00 courtesy credit shows in the order summary. Merchant withheld.'},
  ];
  return <CardShell kicker="THE REAL CASE, 11/26/26" title="This started as a real late delivery, and it was verified.">
    <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '22px 26px'}}>
      {rows.map((r, i) => <Tile key={r.h} style={{...fadeUp(frame, 20 + i * 14), minHeight: 190}}>
        <div style={{fontSize: 33, fontWeight: 700, color: C.navy}}>{r.h}</div>
        <div style={{fontSize: 25, lineHeight: 1.42, marginTop: 12}}>{r.t}</div>
      </Tile>)}
    </div>
    <div style={{...fadeUp(frame, 90), fontSize: 24, color: C.light, marginTop: 26}}>That run used the Muse app plus cua-driver. This entry rebuilds the loop on Muse Ember, shown above on a fictional merchant.</div>
  </CardShell>;
}

function ProblemCard() {
  const frame = useCurrentFrame();
  return <CardShell kicker="THE PROBLEM" title="Merchants can block the agents they spot.">
    <div style={{display: 'flex', gap: 34}}>
      <Tile style={{...fadeUp(frame, 24), flex: 1.15, borderTop: `6px solid ${C.red}`, minHeight: 470}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 16}}><Ban size={40} color={C.red} strokeWidth={1.8}/><div style={{fontSize: 34, fontWeight: 700, color: C.navy}}>Cloud-hosted chatbots</div></div>
        <div style={{fontSize: 32, lineHeight: 1.5, marginTop: 28}}>They run on remote servers. Large merchants can flag automated traffic from those servers and refuse it, so the case may never get resolved.</div>
      </Tile>
      <Tile style={{...fadeUp(frame, 44), flex: 1, borderTop: `6px solid ${C.amber}`, minHeight: 470}}>
        <div style={{display: 'flex', alignItems: 'center', gap: 16}}><Clock size={40} color={C.amber} strokeWidth={1.8}/><div style={{fontSize: 34, fontWeight: 700, color: C.navy}}>Doing it yourself</div></div>
        <div style={{fontSize: 32, lineHeight: 1.5, marginTop: 28}}>Open the chat, wait, argue, wait again. An hour of your attention for a few dollars, taken from the work that matters.</div>
      </Tile>
    </div>
  </CardShell>;
}

function LocalCard() {
  const frame = useCurrentFrame();
  const nodes = [
    {icon: BrainCircuit, h: 'Muse Ember plans', t: 'Reads the case and picks each next step through the Meta Model API.'},
    {icon: MousePointerClick, h: 'cua-driver acts', t: 'Reads the chat and types by accessibility, in a Chrome window on your Mac.'},
    {icon: Globe, h: 'Your own Chrome', t: 'You are already signed in, so it works the same chat you would.'},
  ];
  return <CardShell kicker="THE APPROACH" title="Muse Ember plans. Your Chrome acts. On your Mac.">
    <div style={{display: 'flex', alignItems: 'stretch', gap: 18}}>
      {nodes.map((n, i) => { const Icon = n.icon; return <React.Fragment key={n.h}>
        <Tile style={{...fadeUp(frame, 24 + i * 16), flex: 1, minHeight: 430}}>
          <div style={{display: 'flex', justifyContent: 'space-between', alignItems: 'center'}}><Icon size={52} color={C.azure} strokeWidth={1.7}/></div>
          <div style={{fontSize: 38, fontWeight: 700, color: C.navy, marginTop: 26}}>{n.h}</div>
          <div style={{fontSize: 29, lineHeight: 1.45, marginTop: 16}}>{n.t}</div>
        </Tile>
        {i < 2 ? <div style={{...fadeUp(frame, 30 + i * 16), display: 'flex', alignItems: 'center'}}><ArrowRight size={44} color={C.green}/></div> : null}
      </React.Fragment>; })}
    </div>
    <div style={{...fadeUp(frame, 90), fontSize: 28, color: C.light, marginTop: 40, lineHeight: 1.45}}>Built here: the Muse Ember planner, guardrails, approval, cost meter and the cua-driver channel, re-creating the 11/26/26 case on a scripted retailer, Cartly: a browser agent was blocked, then cua-driver in my own Chrome won a $7 credit, confirmed on the next order.</div>
  </CardShell>;
}

function PrereqCard() {
  const frame = useCurrentFrame();
  const items = [
    {icon: Zap, h: 'Python 3.10 or later', t: 'Standard library only. Nothing to pip install.'},
    {icon: MousePointerClick, h: 'cua-driver (macOS)', t: 'Lets Ember read and type in your Chrome window in the background.'},
    {icon: BrainCircuit, h: 'Meta Model API key', t: 'For live Muse Ember. Mock mode runs with no key.'},
    {icon: Globe, h: 'Google Chrome', t: 'Assumed to be installed already. The repository does not install it.'},
  ];
  return <CardShell kicker="PREREQUISITES" title="Four things to have before you start.">
    <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '24px 28px'}}>
      {items.map((r, i) => { const Icon = r.icon; return <Tile key={r.h} style={{...fadeUp(frame, 20 + i * 12), display: 'flex', gap: 24, minHeight: 215}}>
        <Icon size={46} color={C.azure} strokeWidth={1.7} style={{flexShrink: 0, marginTop: 2}}/>
        <div><div style={{fontSize: 34, fontWeight: 700, color: C.navy}}>{r.h}</div><div style={{fontSize: 27, marginTop: 10, lineHeight: 1.4}}>{r.t}</div></div>
      </Tile>; })}
    </div>
  </CardShell>;
}

type TermLine = {t: string; kind: 'cmd' | 'out' | 'note'; at: number};
function Terminal({kicker, title, lines, foot}: {kicker: string; title: string; lines: TermLine[]; foot?: string}) {
  const frame = useCurrentFrame();
  const col = {cmd: C.white, out: C.light, note: C.green};
  return <CardShell kicker={kicker} title={title}>
    <div style={{...fadeUp(frame, 10), background: '#0f1729', border: '1px solid #ffffff22', borderRadius: 16, padding: '26px 34px', minHeight: 470, boxShadow: '0 30px 100px #0009'}}>
      <div style={{display: 'flex', gap: 10, marginBottom: 22}}>{['#ff5f57', '#febc2e', '#28c840'].map(c => <span key={c} style={{width: 14, height: 14, borderRadius: 14, background: c}}/>)}</div>
      {lines.map((l, i) => {
        const at = l.at * FPS;
        if (frame < at) return null;
        const chars = l.kind === 'cmd' ? Math.min(l.t.length, Math.floor((frame - at) * 1.6)) : l.t.length;
        return <div key={i} style={{fontFamily: 'Menlo, monospace', fontSize: 28, lineHeight: 1.55, color: col[l.kind], whiteSpace: 'pre-wrap', opacity: l.kind === 'out' ? interpolate(frame - at, [0, 8], [0, 1], clamp) : 1}}>{l.kind === 'cmd' ? <span style={{color: C.green}}>$ </span> : null}{l.t.slice(0, chars)}</div>;
      })}
    </div>
    {foot ? <div style={{...fadeUp(frame, 60), fontSize: 26, color: C.light, marginTop: 26, lineHeight: 1.4}}>{foot}</div> : null}
  </CardShell>;
}

function InstallCard() {
  return <Terminal kicker="SETUP 1 OF 4" title="Install cua-driver, reading the script first." lines={[
    {t: 'curl -fsSL https://cua.ai/driver/install.sh -o install.sh', kind: 'cmd', at: 0.8},
    {t: 'less install.sh', kind: 'cmd', at: 3.2},
    {t: 'CUA_DRIVER_NO_CONNECT=1 /bin/bash install.sh', kind: 'cmd', at: 5.2},
    {t: 'cua-driver --version', kind: 'cmd', at: 8},
    {t: 'cua-driver 0.62.1', kind: 'out', at: 9},
  ]} foot="The installer downloads the release and checks it against the release checksums."/>;
}

function PermissionsCard() {
  return <Terminal kicker="SETUP 2 OF 4" title="Grant the two macOS permissions." lines={[
    {t: 'cua-driver permissions grant', kind: 'cmd', at: 0.8},
    {t: 'A short guide walks through both switches.', kind: 'note', at: 2.8},
    {t: 'cua-driver permissions status', kind: 'cmd', at: 4.4},
    {t: 'Accessibility (use your mouse and keyboard): on', kind: 'out', at: 6},
    {t: 'Screen Recording (see your screen):          on', kind: 'out', at: 6.6},
  ]} foot="Accessibility reads and presses things in the window. Screen Recording lets it see the window."/>;
}

function ConfigureCard() {
  return <Terminal kicker="SETUP 3 OF 4" title="Add your key, then check it with one tiny call." lines={[
    {t: 'cp .env.example .env', kind: 'cmd', at: 0.8},
    {t: 'MODEL_API_KEY=********************', kind: 'note', at: 2.6},
    {t: 'python3 -m ember_agent check', kind: 'cmd', at: 4.4},
    {t: "Muse Ember replied: 'ready'", kind: 'out', at: 6.4},
    {t: 'Spend: 1 Ember calls, 14 in and 45 out tokens', kind: 'out', at: 7.2},
  ]} foot="The key stays in your own .env file. Without one, the scripted mock planner runs the same flow."/>;
}

function ServeCard() {
  return <Terminal kicker="SETUP 4 OF 4" title="Start it, then hand over the chat." lines={[
    {t: 'python3 -m ember_agent serve --live --cua', kind: 'cmd', at: 0.8},
    {t: 'Ember Support Agent running. Muse Ember plans; cua-driver works Chrome.', kind: 'out', at: 3.2},
    {t: 'Open http://127.0.0.1:8765/shop in Chrome. That window is the chat.', kind: 'note', at: 4.8},
    {t: 'Pick a case, then keep working on something else.', kind: 'note', at: 6.2},
  ]} foot="Next: that Chrome window, driven in the background."/>;
}


function GuardsCard() {
  const frame = useCurrentFrame();
  const rows = [
    {icon: ShieldCheck, h: 'A check, limit or block ends the run', t: 'Detected in code on every incoming line. The step is handed to you.'},
    {icon: UserCheck, h: 'No acceptance without your approval', t: 'A yes is held back until you approve that exact offer. Resolved needs the rep to confirm it.'},
    {icon: Coins, h: 'Spend caps', t: 'A per run cap, plus a total budget read from a local ledger.'},
    {icon: Pause, h: 'Step cap of 12', t: 'Any run that loops ends on its own.'},
    {icon: BrainCircuit, h: 'Small context on purpose', t: 'Case summary and the newest six lines. No screenshots, no passwords.'},
    {icon: Lock, h: 'Locked down by default', t: 'A public server runs the mock only. Live mode needs an owner only flag.'},
  ];
  return <CardShell kicker="GUARDRAILS" title="Never past a check.">
    <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '20px 24px'}}>
      {rows.map((r, i) => { const Icon = r.icon; return <Tile key={r.h} style={{...fadeUp(frame, 20 + i * 12), display: 'flex', gap: 22, padding: '26px 30px'}}>
        <Icon size={36} color={C.azure} strokeWidth={1.7} style={{flexShrink: 0, marginTop: 4}}/>
        <div><div style={{fontSize: 29, fontWeight: 700, color: C.navy}}>{r.h}</div><div style={{fontSize: 23, marginTop: 8, lineHeight: 1.4}}>{r.t}</div></div>
      </Tile>; })}
    </div>
  </CardShell>;
}

function BenefitsCard() {
  const frame = useCurrentFrame();
  const items = [
    {icon: Target, h: 'Keeps you on your priorities', t: 'You spend your time on higher value work. Ember reports back with a result to approve.'},
    {icon: Monitor, h: 'Runs in the background', t: 'cua-driver works the window without taking over your screen or keyboard.'},
    {icon: Globe, h: 'Runs local to the merchant', t: 'Your Mac and your own Chrome, so it avoids the anti-bot blocking that hits cloud agents. Muse Ember plans on the back end.'},
    {icon: Hand, h: 'Stops where a human is needed', t: 'A check, a limit, a block or a no-AI notice comes to you.'},
  ];
  return <CardShell kicker="WHY IT MATTERS" title="Why hand the chat to Ember.">
    <div style={{display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '22px 28px'}}>
      {items.map((r, i) => { const Icon = r.icon; return <Tile key={r.h} style={{...fadeUp(frame, 22 + i * 14), display: 'flex', gap: 24, minHeight: 205}}>
        <Icon size={46} color={C.azure} strokeWidth={1.7} style={{flexShrink: 0, marginTop: 2}}/>
        <div><div style={{fontSize: 34, fontWeight: 700, color: C.navy}}>{r.h}</div><div style={{fontSize: 26, marginTop: 10, lineHeight: 1.4}}>{r.t}</div></div>
      </Tile>; })}
    </div>
    <div style={{...fadeUp(frame, 90), display: 'flex', alignItems: 'center', gap: 16, marginTop: 28, fontSize: 28, color: C.light}}><Coins size={32} color={C.green} strokeWidth={1.8}/>And low cost: about a fifth of a cent per case on Muse Ember.</div>
  </CardShell>;
}

function EndCard() {
  const frame = useCurrentFrame();
  return <AbsoluteFill style={{padding: '210px 150px'}}>
    <Sparkles size={54} color={C.green} style={fadeUp(frame)}/>
    <div style={{...fadeUp(frame, 8), fontSize: 96, fontWeight: 700, letterSpacing: -2.5, marginTop: 26, lineHeight: 1.05}}>Ember Support Agent</div>
    <div style={{...fadeUp(frame, 24), fontSize: 42, color: C.green, marginTop: 30, fontWeight: 700}}>On your priorities. In the background. Local to the merchant.</div>
    <div style={{...fadeUp(frame, 36), fontSize: 36, color: C.white, marginTop: 14}}>Handed back to you whenever a human is needed.</div>
    <div style={{...fadeUp(frame, 52), fontSize: 27, color: C.light, marginTop: 40, lineHeight: 1.5}}>Built solo on Muse Ember through the Meta Model API.<br/>Python standard library only. Mock mode runs with no key.</div>
  </AbsoluteFill>;
}

const cardFor: Record<string, React.FC> = {title: TitleCard, real: RealCard, problem: ProblemCard, local: LocalCard, prereq: PrereqCard, install: InstallCard, permissions: PermissionsCard, configure: ConfigureCard, serve: ServeCard, guards: GuardsCard, benefits: BenefitsCard, end: EndCard};

export function EmberDemo() {
  const frame = useCurrentFrame();
  const clock = `${String(Math.floor(frame / 1800)).padStart(2, '0')}:${String(Math.floor(frame / 30) % 60).padStart(2, '0')} / 03:00`;
  return <AbsoluteFill style={{fontFamily: 'Aptos, "Segoe UI", -apple-system, sans-serif', background: C.deep, color: C.white}}>
    <AbsoluteFill style={{background: `radial-gradient(ellipse at 15% 5%,${C.navy},transparent 60%),radial-gradient(ellipse at 90% 95%,${C.azure}55,transparent 55%),linear-gradient(150deg,${C.navy},${C.deep})`}}/>
    {timeline.map(s => { const Card = cardFor[s.id]; return <Sequence key={s.id} from={s.from} durationInFrames={s.seconds * FPS} name={s.id}>
      {Card ? <Card/> : s.id === 'cua' ? <CuaScene scene={s}/> : <><Browser scene={s}/><Panel chapter={s.chapter}/></>}
    </Sequence>; })}
    {captions.map((c, i) => { const s = timeline.find(t => t.id === c.scene)!; return <Sequence key={i} from={s.from + c.from * FPS} durationInFrames={(c.to - c.from) * FPS} name={c.kicker}><CaptionBar cap={c}/></Sequence>; })}
    <div style={{position: 'absolute', right: 60, bottom: 12, fontSize: 12, color: C.light, fontVariantNumeric: 'tabular-nums'}}>{clock}</div>
    <div style={{position: 'absolute', left: 60, top: 14, fontSize: 13, letterSpacing: 3, color: C.green, fontWeight: 700}}>EMBER SUPPORT AGENT</div>
    <div style={{position: 'absolute', bottom: 0, left: 0, height: 4, width: `${(frame / 5399) * 100}%`, background: `linear-gradient(90deg,${C.cyan},${C.green})`}}/>
    <Audio src={staticFile('audio/upbeat-bg.mp3')} volume={(f: number) => 0.28 * interpolate(f, [0, 45, 5400 - 90, 5400], [0, 1, 1, 0], clamp)}/>
  </AbsoluteFill>;
}
