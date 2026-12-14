import React from 'react';
import { AbsoluteFill, Easing, interpolate, Sequence, spring, useCurrentFrame, useVideoConfig } from 'remotion';
import { loadFont as loadSans } from '@remotion/google-fonts/PublicSans';
import { loadFont as loadSerif } from '@remotion/google-fonts/SourceSerif4';
import demo from '../public/demo.json';

const { fontFamily: SANS } = loadSans();
const { fontFamily: SERIF } = loadSerif();

const C = {
  ink: '#1d2433', muted: '#5b6577', paper: '#fbfcfd', rule: '#dce2ea', navy: '#0f3d5c',
  struck: '#b42318', inserted: '#146c43', wash: '#eef3f8', struckBg: '#fbe7e5', insertedBg: '#e3f3ea',
};

// ── Timeline (30 fps) ────────────────────────────────────────────────────────
// Planned Hugging Face Space address; re-render if the Space gets another name.
export const SITE_URL = 'sebigraph.vercel.app';
// The free checker (the product) comes first; the AI comparison follows as the proof.
export const T = { title: 0, checker: 120, problem: 340, graph: 620, outro: 980 };
export const DURATION = 1130;

const graphArm = demo.arms.find(a => a.arm === 'graph_supersession')!;
const ragArm = demo.arms.find(a => a.arm === 'hybrid_rerank')!;
const QUESTION = demo.question;

const ease = (f: number, a: number, b: number, from = 0, to = 1) =>
  interpolate(f, [a, b], [from, to], { extrapolateLeft: 'clamp', extrapolateRight: 'clamp', easing: Easing.bezier(0.2, 0.7, 0.2, 1) });
const fadeIn = (f: number, at: number, dur = 14) => ease(f, at, at + dur);
const typed = (f: number, text: string, at: number, cps = 55) =>
  text.slice(0, Math.max(0, Math.floor(((f - at) / 30) * cps)));

// Sentence of an answer that carries the claim, highlighted on screen.
const pick = (text: string, needle: string) => {
  const i = text.indexOf(needle);
  return i < 0 ? [text, '', ''] : [text.slice(0, i), needle, text.slice(i + needle.length)];
};

const Frame: React.FC<{ children: React.ReactNode }> = ({ children }) => (
  <AbsoluteFill style={{ background: C.paper, fontFamily: SANS, color: C.ink }}>{children}</AbsoluteFill>
);

// ── 1. Title ─────────────────────────────────────────────────────────────────
const Title: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Frame>
      <div style={{ position: 'absolute', left: 160, top: 300, width: 1500 }}>
        <div style={{ fontFamily: SERIF, fontSize: 104, fontWeight: 600, lineHeight: 1.08, letterSpacing: -2, opacity: fadeIn(f, 4), transform: `translateY(${ease(f, 4, 22, 24, 0)}px)` }}>
          Does your policy cite a rule SEBI already replaced?
        </div>
        <div style={{ fontSize: 40, color: C.muted, marginTop: 36, opacity: fadeIn(f, 40), maxWidth: 1300, lineHeight: 1.35 }}>
          The SEBI (Stock Brokers) Regulations, 1992 were repealed on 7 January 2026. Master circulars are re-issued every year.
        </div>
      </div>
    </Frame>
  );
};

// ── Shared UI pieces (rebuilt from src/sebigraph/web/static) ─────────────────
const AskBox: React.FC<{ f: number; at: number }> = ({ f, at }) => (
  <div style={{ background: '#fff', border: `2px solid ${C.ink}`, borderRadius: 14, padding: '22px 26px', fontSize: 30, lineHeight: 1.4, minHeight: 120 }}>
    {typed(f, QUESTION, at)}
    <span style={{ opacity: Math.floor(f / 15) % 2 ? 0 : 1, color: C.navy }}>|</span>
  </div>
);

const Card: React.FC<{ title: string; accent?: boolean; style?: React.CSSProperties; children: React.ReactNode }> = ({ title, accent, style, children }) => (
  <div style={{ background: '#fff', border: `${accent ? 3 : 1.5}px solid ${accent ? C.navy : C.rule}`, borderRadius: 14, padding: '26px 32px', ...style }}>
    <div style={{ fontSize: 24, fontWeight: 700, marginBottom: 14 }}>{title}</div>
    {children}
  </div>
);

const Verdict: React.FC<{ ok: boolean; text: string; f: number; at: number }> = ({ ok, text, f, at }) => {
  const { fps } = useVideoConfig();
  const s = spring({ frame: f - at, fps, config: { damping: 14, stiffness: 160 } });
  return (
    <div style={{
      display: 'inline-block', marginTop: 18, padding: '10px 18px', borderRadius: 8, fontSize: 26, fontWeight: 700,
      background: ok ? C.insertedBg : C.struckBg, color: ok ? C.inserted : C.struck,
      opacity: f >= at ? 1 : 0, transform: `scale(${0.85 + 0.15 * s})`, transformOrigin: 'left center',
    }}>{text}</div>
  );
};

const Highlighted: React.FC<{ text: string; needle: string; f: number; at: number; color: string; size?: number }> = ({ text, needle, f, at, color, size = 27 }) => {
  const [a, b, c] = pick(text, needle);
  const w = ease(f, at, at + 20) * 100;
  return (
    <div style={{ fontFamily: SERIF, fontSize: size, lineHeight: 1.55 }}>
      <span style={{ color: C.muted }}>{a}</span>
      <span style={{ backgroundImage: `linear-gradient(${color}33, ${color}33)`, backgroundSize: `${w}% 100%`, backgroundRepeat: 'no-repeat', color: C.ink, fontWeight: 600 }}>{b}</span>
      <span style={{ color: C.muted }}>{c}</span>
    </div>
  );
};

// ── 2. Vector RAG gets it wrong ─────────────────────────────────────────────
const Problem: React.FC = () => {
  const f = useCurrentFrame();
  const ragText = ragArm.answer.split('. ').slice(0, 1).join('. ') + '. … ' + 'Hence, the regulatory basis and the Master Circular it amends are still current.';
  return (
    <Frame>
      <div style={{ position: 'absolute', left: 160, top: 170, width: 1600 }}>
        <div style={{ fontSize: 28, color: C.muted, marginBottom: 16, opacity: fadeIn(f, 0) }}>The same graph, behind an AI answer. A compliance officer asks:</div>
        <AskBox f={f} at={8} />
        <div style={{ opacity: fadeIn(f, 110), transform: `translateY(${ease(f, 110, 130, 30, 0)}px)`, marginTop: 34 }}>
          <Card title="Vector RAG (hybrid search + rerank)">
            <Highlighted text={ragText} needle="Hence, the regulatory basis and the Master Circular it amends are still current." f={f} at={150} color={C.struck} />
            <Verdict ok={false} f={f} at={200} text="Wrong. The 1996 Regulations were repealed." />
          </Card>
        </div>
      </div>
    </Frame>
  );
};

// ── 3. The graph walks the chain ────────────────────────────────────────────
const Node: React.FC<{ f: number; at: number; label: string; sub: string; kind: 'plain' | 'old' | 'new' }> = ({ f, at, label, sub, kind }) => {
  const color = kind === 'old' ? C.struck : kind === 'new' ? C.inserted : C.ink;
  return (
    <div style={{ opacity: fadeIn(f, at), transform: `translateX(${ease(f, at, at + 16, -24, 0)}px)`, display: 'flex', gap: 22, alignItems: 'flex-start', marginBottom: 26 }}>
      <div style={{ width: 22, height: 22, borderRadius: 11, border: `3px solid ${color}`, background: '#fff', marginTop: 8, flex: 'none' }} />
      <div>
        <div style={{ fontSize: 30, fontWeight: 600, color, textDecoration: kind === 'old' ? 'line-through' : kind === 'new' ? 'underline' : 'none', textUnderlineOffset: 6, textDecorationThickness: 3 }}>{label}</div>
        <div style={{ fontSize: 22, color: C.muted, marginTop: 2 }}>{sub}</div>
      </div>
    </div>
  );
};

const Edge: React.FC<{ f: number; at: number; label: string }> = ({ f, at, label }) => (
  <div style={{ marginLeft: 9, borderLeft: `3px solid ${C.rule}`, padding: '0 0 22px 32px', marginTop: -18, marginBottom: 8, opacity: fadeIn(f, at), fontSize: 22, color: C.navy, fontWeight: 600 }}>
    <span style={{ fontFamily: 'Consolas, monospace', background: C.wash, padding: '3px 10px', borderRadius: 5 }}>{label}</span>
  </div>
);

const Graph: React.FC = () => {
  const f = useCurrentFrame();
  const src = graphArm.sources[0];
  return (
    <Frame>
      <div style={{ position: 'absolute', left: 160, top: 190, fontSize: 30, color: C.muted, opacity: fadeIn(f, 0) }}>
        Same question, same passages, same model. Now HydraDB checks what replaced what.
      </div>
      <div style={{ position: 'absolute', left: 160, top: 300, width: 700 }}>
        <Node f={f} at={20} kind="plain" label={src.circular} sub={`${src.date} ${src.subject}`} />
        <Edge f={f} at={52} label="UNDER_REGULATION" />
        <Node f={f} at={70} kind="old" label="SEBI (Mutual Funds) Regulations, 1996" sub="the basis the circular cites" />
        <Edge f={f} at={104} label="REPLACED_BY" />
        <Node f={f} at={122} kind="new" label="SEBI (Mutual Funds) Regulations, 2026" sub="in force today" />
      </div>
      <div style={{ position: 'absolute', left: 960, top: 300, width: 800, opacity: fadeIn(f, 170), transform: `translateY(${ease(f, 170, 190, 30, 0)}px)` }}>
        <Card title="HydraDB graph" accent>
          <Highlighted text={graphArm.answer.split('. ').slice(1).join('. ')} needle="the SEBI (Mutual Funds) Regulations, 1996 have been repealed and replaced by SEBI (Mutual Funds) Regulations, 2026" f={f} at={205} color={C.inserted} size={26} />
          <Verdict ok f={f} at={255} text="Matches the gold answer" />
        </Card>
      </div>
    </Frame>
  );
};

// ── 4. The product: the citation checker (rebuilt from src/sebigraph/web/static) ──
const POLICY = 'Client onboarding follows SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/90. InvIT disclosures follow SEBI/HO/DDHS-PoD-2/P/CIR/2024/44. Nominations follow SEBI/HO/XYZ/2021/577.';
const ROWS = [
  { c: 'SEBI/HO/MIRSD/MIRSD-PoD/P/CIR/2025/90', sub: 'Master Circular for Stock Brokers', badge: 'Rests on a repealed regulation', tone: 'warn',
    note: 'Issued under the Stock Brokers Regulations, 1992, repealed and replaced by the 2026 Regulations' },
  { c: 'SEBI/HO/DDHS-PoD-2/P/CIR/2024/44', sub: 'Master Circular for InvITs', badge: 'Superseded', tone: 'old',
    note: 'Replaced by SEBI/HO/DDHS-PoD-2/P/CIR/2025/102, issued 2025-07-11' },
  { c: 'SEBI/HO/XYZ/2021/577', sub: '', badge: 'Not in our corpus', tone: 'muted', note: 'Check sebi.gov.in' },
];
const Checker: React.FC = () => {
  const f = useCurrentFrame();
  const tone = (t: string) => (t === 'old' ? C.struck : t === 'warn' ? '#9a5b00' : C.muted);
  const bg = (t: string) => (t === 'old' ? C.struckBg : t === 'warn' ? '#fff4e0' : C.wash);
  return (
    <Frame>
      <div style={{ position: 'absolute', left: 160, top: 110, width: 1600 }}>
        <div style={{ fontFamily: SERIF, fontSize: 54, fontWeight: 600, opacity: fadeIn(f, 0) }}>Paste your policy. No AI involved.</div>
        <div style={{ background: '#fff', border: `2px solid ${C.ink}`, borderRadius: 14, padding: '18px 24px', fontSize: 24, lineHeight: 1.45, marginTop: 26, minHeight: 104 }}>
          {typed(f, POLICY, 10, 110)}
        </div>
        <div style={{ marginTop: 26 }}>
          {ROWS.map((r, i) => {
            const at = 70 + i * 16;
            return (
              <div key={r.c} style={{ display: 'flex', gap: 28, alignItems: 'center', padding: '16px 0', borderTop: `1px solid ${C.rule}`, opacity: fadeIn(f, at), transform: `translateY(${ease(f, at, at + 14, 16, 0)}px)` }}>
                <div style={{ width: 640 }}>
                  <div style={{ fontFamily: 'Consolas, monospace', fontSize: 22, color: tone(r.tone) }}>{r.c}</div>
                  <div style={{ fontSize: 20, color: C.muted }}>{r.sub}</div>
                </div>
                <div style={{ fontSize: 22, fontWeight: 700, color: tone(r.tone), background: bg(r.tone), padding: '8px 14px', borderRadius: 8, width: 330 }}>{r.badge}</div>
                <div style={{ fontSize: 21, color: C.ink, flex: 1 }}>{r.note}</div>
              </div>
            );
          })}
        </div>
        <div style={{ fontSize: 22, color: C.muted, marginTop: 22, opacity: fadeIn(f, 150) }}>
          Benchmark, 195 held-out questions: graph answers 70.3% vs 66.2% for the best vector RAG, within run-to-run
          noise; the clear gain is on repealed regulations. Reruns offline with <span style={{ fontFamily: 'Consolas, monospace', color: C.ink }}>make eval</span>.
        </div>
      </div>
    </Frame>
  );
};

// ── 5. Outro ────────────────────────────────────────────────────────────────
const Outro: React.FC = () => {
  const f = useCurrentFrame();
  return (
    <Frame>
      <div style={{ position: 'absolute', left: 160, top: 330 }}>
        <div style={{ fontSize: 120, fontWeight: 700, letterSpacing: -3, opacity: fadeIn(f, 0) }}>SEBIGraph</div>
        <div style={{ fontFamily: SERIF, fontSize: 44, color: C.muted, marginTop: 10, opacity: fadeIn(f, 12) }}>
          Paste your policy. See which circulars it cites were replaced.
        </div>
        <div style={{ fontSize: 30, marginTop: 50, opacity: fadeIn(f, 30), color: C.navy, fontWeight: 600 }}>
          Free citation check, no AI involved. Built on HydraDB and SelfGraph. Open source.
        </div>
        <div style={{ fontSize: 56, marginTop: 40, opacity: fadeIn(f, 40), fontWeight: 700, color: C.ink }}>
          Try it: {SITE_URL}
        </div>
      </div>
    </Frame>
  );
};

export const Launch: React.FC = () => (
  <AbsoluteFill style={{ background: C.paper }}>
    <Sequence from={T.title} durationInFrames={T.problem - T.title}><Title /></Sequence>
    <Sequence from={T.checker} durationInFrames={T.problem - T.checker}><Checker /></Sequence>
    <Sequence from={T.problem} durationInFrames={T.graph - T.problem}><Problem /></Sequence>
    <Sequence from={T.graph} durationInFrames={T.outro - T.graph}><Graph /></Sequence>
    <Sequence from={T.outro} durationInFrames={DURATION - T.outro}><Outro /></Sequence>
  </AbsoluteFill>
);
