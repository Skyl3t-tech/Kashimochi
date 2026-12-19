// Shared labels and lists: word kinds, translation services, karaoke colours, local AI models, interface languages. Part of the window's scripts (index.html loads them in order; they share one global scope).
// ---------- first run ----------
const isMac = () => S.boot?.platform === 'darwin';
// the three translation services, explained the same way in the tour and in Settings
const TR_INFO = {
  builtin: { name: 'Built-in (works offline)', what: 'A translation model that runs inside かしもち, on this computer.', cost: 'Free, no limit. No account or key.',
    good: 'Nothing to set up. Private, and works offline once downloaded.', mind: 'Downloads about 1.1 GB the first time you translate. Plainer than the local AI or DeepL.' },
  llm: { name: 'Local AI (Ollama)', what: 'An AI that runs on your computer.', cost: 'Free, no limit. No account or key.',
    good: 'Private and works offline. Understands lyrics well.', mind: 'A one-time download of 2.5 to 9 GB. Slower than the online services, faster with a good graphics card.' },
  deepl: { name: 'DeepL', what: 'An online translation service.', cost: 'Free: 1,000,000 characters in total for a new account (API Developer plan). Older API Free accounts: 500,000 a month. More needs the paid API Growth plan.',
    good: 'Very natural translations, fast.', mind: 'Needs a DeepL account and its API key. Sign-up may ask for a bank card.' },
  ms: { name: 'Microsoft Translator', what: 'An online translation service, part of Microsoft Azure.', cost: 'Free: 2 million characters every month (Free F0 tier). Only charged if you choose the paid S1 tier.',
    good: 'Fast, with the most free translation.', mind: 'Needs an Azure account and a Translator key. Azure sign-up asks for a bank card to check who you are.' },
};
const TR_NOTE = 'Each song is translated once and then kept, and a song is usually around 1,000 characters, so the free amounts last for hundreds of songs. When a free amount runs out, translations stop: nothing is charged unless you upgrade yourself.';
const trInfoHtml = k => { const i = TR_INFO[k]; return `<div class="tr-info"><div><b>Cost</b> ${i.cost}</div><div><b>Good at</b> ${i.good}</div><div><b>Keep in mind</b> ${i.mind}</div></div>`; };
// kinds of words: their names on cards, and the groups for focused review sessions
const POS_LABEL = { noun: 'Noun', verb: 'Verb', adjective: 'Adjective', 'na-adjective': 'Na-adjective', adverb: 'Adverb', pronoun: 'Pronoun',
  determiner: 'Determiner', name: 'Name', auxiliary: 'Auxiliary verb', root: 'Root', word: 'Word' };
const HOW_LABEL = { 'noun form': 'noun form', 'describing form': 'describing form', past: 'past', negative: 'negative', 'te-form': 'te-form', ongoing: '-ing (ongoing)', must: 'must (have to)' };
const REVIEW_GROUPS = [['', 'All kinds'], ['nouns', 'Nouns'], ['verbs', 'Verbs'], ['adjectives', 'Adjectives'], ['adverbs', 'Adverbs'], ['other', 'Other words'], ['sentences', 'Sentences']];
const newFmt = n => n && n.kind !== 'sentence' && n.fmt >= 2 && n.form;
// "Verb · past" chips for a word
const posKind = p => { p = (p || '').toLowerCase(); return ['na-adjective', 'pronoun', 'adverb', 'adjective', 'auxiliary', 'verb', 'noun', 'determiner', 'name'].find(k => p.includes(k)) || p.split(',')[0].trim(); };
const typeChips = (pos, how) => (pos = posKind(pos)) || how ? `<span class="wtype">${pos ? `<span class="tag">${esc(POS_LABEL[pos] || pos)}</span>` : ''}${how ? `<span class="tag soft">${esc(HOW_LABEL[how] || how)}</span>` : ''}</span>` : '';
// Korean words written together with their particle: 날 = 나 + 를
const contrLine = (parts, lang = 'ko') => parts ? `<div class="contr"><span class="tag soft">Contraction</span> <span lang="${lang}">${esc(parts)}</span></div>` : '';
// the dictionary form under a word, when it's written differently in the lyrics
const dictLine = n => n.form && n.form !== n.lemma ? `<div class="dict-form"><span class="faint">Dictionary form</span> <b lang="${n.lang}">${esc(n.lemma)}</b>${n.reading ? ` <span class="faint">${esc(n.reading)}</span>` : ''}</div>` : '';
const KARA_PRESETS = ['#ffd84d', '#ff6fae', '#5fd3ff', '#7dffa0', '#ff8a3d', '#ffffff'];
const LLM_CHOICES = [['qwen3:4b', 'Light', 'qwen3:4b, about 2.5 GB. For computers without a strong graphics card'], ['qwen3:8b', 'Recommended', 'qwen3:8b, about 5 GB'], ['qwen3:14b', 'Best', 'qwen3:14b, about 9 GB. Needs a strong graphics card']];
const UI_LANGS = [['en', 'English'], ['fr', 'Français'], ['ja', '日本語'], ['ko', '한국어'], ['zh-Hans', '简体中文'], ['zh-Hant', '繁體中文'], ['es', 'Español']];
