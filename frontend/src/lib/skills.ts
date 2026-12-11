import type { SkillCategory } from "@/types/tailorcv";

const LANGUAGE_PATTERNS = [
  /^python$/i,
  /^java$/i,
  /^javascript$/i,
  /^typescript$/i,
  /^go(lang)?$/i,
  /^rust$/i,
  /^c\+\+$/i,
  /^c#$/i,
  /^c$/i,
  /^sql$/i,
  /^html(\/css|5)?$/i,
  /^css3?$/i,
  /^ruby$/i,
  /^php$/i,
  /^kotlin$/i,
  /^swift$/i,
  /^scala$/i,
  /^bash$/i,
  /^shell/i,
  /\bprogramming\b/i,
];

const AI_LLM_PATTERNS = [
  /\bllm/i,
  /\bai\b/i,
  /\bprompt/i,
  /\bagent/i,
  /\btool[- ]calling/i,
  /\brag\b/i,
  /\bgenerative/i,
  /\bmachine learning\b/i,
  /\bdeep learning\b/i,
  /\bnlp\b/i,
  /\blangchain/i,
  /\blanggraph/i,
  /\bpytorch/i,
  /\btensorflow/i,
  /\bhugging\s?face/i,
  /\bembedding/i,
  /\bvector/i,
  /\bfine[- ]?tuning/i,
];

const FRAMEWORK_API_PATTERNS = [
  /\brest\s*api/i,
  /\bgraphql/i,
  /\bgrpc/i,
  /\bapi(s)?\b/i,
  /\bfastapi/i,
  /\bdjango/i,
  /\bflask/i,
  /\breact/i,
  /\bnext\.?js/i,
  /\bnode\.?js/i,
  /\bexpress/i,
  /\bspring/i,
  /\bvue/i,
  /\bangular/i,
  /\btailwind/i,
  /\.net/i,
  /\bmicroservice/i,
  /\badapter pattern/i,
  /\bdesign pattern/i,
  /\bframework/i,
  /\bintegration/i,
  /\b3d graphics\b/i,
];

const CLOUD_DATA_PATTERNS = [
  /\baws\b/i,
  /\bgcp\b/i,
  /\bazure\b/i,
  /\bcloud\b/i,
  /\bdocker\b/i,
  /\bkubernetes\b/i,
  /\bk8s\b/i,
  /\bterraform\b/i,
  /\bci\/cd\b/i,
  /\bpostgres/i,
  /\bmysql\b/i,
  /\bsqlite\b/i,
  /\bmongodb\b/i,
  /\bredis\b/i,
  /\bkafka\b/i,
  /\bspark\b/i,
  /\bsnowflake\b/i,
  /\bsupabase\b/i,
  /\bvercel\b/i,
  /\bdatabase/i,
];

function matchExistingCategory(
  existing: SkillCategory[],
  hints: string[]
): string | null {
  for (const cat of existing) {
    const lower = cat.category.toLowerCase();
    if (hints.some((h) => lower.includes(h))) {
      return cat.category;
    }
  }
  return null;
}

export function categorizeSkill(
  skill: string,
  existingCategories: SkillCategory[]
): string {
  const s = skill.trim();

  if (LANGUAGE_PATTERNS.some((re) => re.test(s))) {
    return (
      matchExistingCategory(existingCategories, ["language", "programming"]) ||
      "Languages"
    );
  }
  if (AI_LLM_PATTERNS.some((re) => re.test(s))) {
    return (
      matchExistingCategory(existingCategories, ["ai", "llm", "ml", "genai"]) ||
      "AI & LLM Tools"
    );
  }
  if (FRAMEWORK_API_PATTERNS.some((re) => re.test(s))) {
    return (
      matchExistingCategory(existingCategories, ["framework", "api", "architecture", "web"]) ||
      "Frameworks & APIs"
    );
  }
  if (CLOUD_DATA_PATTERNS.some((re) => re.test(s))) {
    return (
      matchExistingCategory(existingCategories, ["cloud", "devops", "data", "infra"]) ||
      "Cloud & Databases"
    );
  }
  return (
    matchExistingCategory(existingCategories, ["tool", "platform", "technical", "other"]) ||
    "Tools & Practices"
  );
}

export function formatSkillsText(skills: SkillCategory[]): string {
  return skills
    .filter((cat) => cat.items.some((i) => i.trim().length > 0))
    .map((cat) => {
      const name = (cat.category || "Technical Skills").trim();
      const items = cat.items.map((i) => i.trim()).filter(Boolean);
      return `${name}: ${items.join(", ")}`;
    })
    .join("\n");
}

export function parseSkillsText(text: string): SkillCategory[] {
  if (!text || !text.trim()) return [];
  let rawLines = text
    .split(/[\r\n]+/)
    .map((l) => l.trim())
    .filter(Boolean);
  if (rawLines.length === 1 && rawLines[0]!.includes("|")) {
    rawLines = rawLines[0]!
      .split("|")
      .map((s) => s.trim())
      .filter(Boolean);
  }

  const out: SkillCategory[] = [];
  const byName = new Map<string, SkillCategory>();

  for (const line of rawLines) {
    let catLabel = "Technical Skills";
    let itemsRaw = line;
    const colonIdx = line.indexOf(":");
    if (colonIdx !== -1) {
      catLabel = line.slice(0, colonIdx).trim() || "Technical Skills";
      itemsRaw = line.slice(colonIdx + 1);
    }

    const items = itemsRaw
      .split(",")
      .map((s) => s.trim())
      .filter(Boolean);
    if (items.length === 0) continue;

    const key = catLabel.toLowerCase();
    let target = byName.get(key);
    if (!target) {
      target = { category: catLabel, items: [] };
      byName.set(key, target);
      out.push(target);
    }

    const seen = new Set(target.items.map((i) => i.toLowerCase()));
    for (const item of items) {
      if (!seen.has(item.toLowerCase())) {
        seen.add(item.toLowerCase());
        target.items.push(item);
      }
    }
  }
  return out;
}

export function mergeSkillsIntoCategories(
  existingSkills: SkillCategory[],
  skillsToAdd: string[]
): SkillCategory[] {
  const cloned: SkillCategory[] = existingSkills.map((cat) => ({
    category: cat.category || "Technical Skills",
    items: cat.items.map((i) => i.trim()).filter(Boolean),
  }));

  const existingAll = new Set(
    cloned.flatMap((c) => c.items.map((i) => i.toLowerCase()))
  );

  for (const rawSkill of skillsToAdd) {
    const clean = rawSkill.trim();
    if (!clean || existingAll.has(clean.toLowerCase())) continue;
    existingAll.add(clean.toLowerCase());

    const targetCategoryName = categorizeSkill(clean, cloned);
    let bucket = cloned.find(
      (c) => c.category.toLowerCase() === targetCategoryName.toLowerCase()
    );
    if (!bucket) {
      bucket = { category: targetCategoryName, items: [] };
      cloned.push(bucket);
    }
    bucket.items.push(clean);
  }

  return cloned.filter((c) => c.items.length > 0);
}
