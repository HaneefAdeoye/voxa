export const REACTION_TAGS = ["[laugh]", "[chuckle]", "[cough]"] as const;

export type ReactionTag = (typeof REACTION_TAGS)[number];

export interface AutoTagInsertion {
  index: number;
  tag: ReactionTag;
}

export interface AutoTagResult {
  text: string;
  insertions: AutoTagInsertion[];
}

/** A sentence with its terminal punctuation and any closing quote. */
const SENTENCE_PATTERN = /[^.!?\n]+[.!?]+["')\]]*|[^.!?\n]+$/g;
const EXISTING_TAG = /\[(?:laugh|chuckle|cough)\]/i;
const LEADING_TAGS = /^(?:\[(?:laugh|chuckle|cough)\]\s*)+/i;
const NEGATION = /\b(?:not|never|no)\b|n't\b/i;

const COUGH_CUE =
  /\b(?:cough(?:s|ed|ing)?|ahem|clears? (?:his|her|their|my|your|the) throat|throat clear(?:s|ed|ing)?)\b/i;
const LAUGH_CUE =
  /\b(?:ha(?:ha)+h?|he(?:he)+h?|lol|lmao|rofl|hilarious|hysterical|laugh(?:s|ed|ing)?|laughes|giggl(?:e|es|ed|ing)|chuckl(?:e|es|ed|ing)|snicker(?:s|ed|ing)?|snort(?:s|ed|ing)?)\b/i;
const CHUCKLE_CUE =
  /\b(?:wry|amused|amusing|smirk(?:s|ed|ing)?|sarcas(?:m|tic)|ironic|teas(?:e|es|ed|ing))\b/i;

function reactionFor(sentence: string): ReactionTag | null {
  // A tag left at the start of this segment belongs to the previous sentence;
  // only a tag inside the actual sentence means it was already handled.
  const body = sentence.trim().replace(LEADING_TAGS, "");
  if (EXISTING_TAG.test(body)) return null;
  if (NEGATION.test(body)) return null;
  if (COUGH_CUE.test(body)) return "[cough]";
  if (LAUGH_CUE.test(body)) return "[laugh]";
  if (CHUCKLE_CUE.test(body)) return "[chuckle]";
  return null;
}

/**
 * Insert reaction tags after sentences that explicitly describe laughter or a
 * cough. Deliberately conservative: it only reacts to stated vocal cues, never
 * guesses that a line is funny, and never touches a sentence that already has
 * a tag or contains a negation ("she did not laugh").
 */
export function autoTagScript(source: string, limit = 200): AutoTagResult {
  const insertions: AutoTagInsertion[] = [];
  for (const match of source.matchAll(SENTENCE_PATTERN)) {
    if (insertions.length >= limit) break;
    const sentence = match[0];
    const tag = reactionFor(sentence);
    if (!tag) continue;
    let index = (match.index ?? 0) + sentence.length;
    while (index > (match.index ?? 0) && /\s/.test(source[index - 1] ?? "")) index -= 1;
    insertions.push({ index, tag });
  }

  if (insertions.length === 0) {
    return { text: source, insertions };
  }

  // Apply from the end so earlier offsets remain valid.
  let text = source;
  for (const insertion of [...insertions].reverse()) {
    text = `${text.slice(0, insertion.index)} ${insertion.tag}${text.slice(insertion.index)}`;
  }
  return { text, insertions };
}
