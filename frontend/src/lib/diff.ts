export interface DiffToken {
  text: string;
  type: "equal" | "removed" | "added";
}

function tokenizeWordsAndSpaces(input: string): string[] {
  return input.match(/\S+|\s+/g) ?? [];
}

/**
 * Compute word-level LCS diff between original and tailored bullet strings.
 * Preserves whitespace cleanly so red/green inline word highlights render crisply.
 */
export function computeWordDiff(
  original: string,
  tailored: string
): { originalTokens: DiffToken[]; tailoredTokens: DiffToken[] } {
  const a = tokenizeWordsAndSpaces(original.trim());
  const b = tokenizeWordsAndSpaces(tailored.trim());

  const m = a.length;
  const n = b.length;

  // Guard against degenerate long text inputs
  if (m * n > 25000) {
    return {
      originalTokens: original ? [{ text: original, type: "removed" }] : [],
      tailoredTokens: tailored ? [{ text: tailored, type: "added" }] : [],
    };
  }

  const dp: number[][] = Array.from({ length: m + 1 }, () =>
    Array<number>(n + 1).fill(0)
  );

  for (let i = m - 1; i >= 0; i -= 1) {
    for (let j = n - 1; j >= 0; j -= 1) {
      const aWord = a[i] ?? "";
      const bWord = b[j] ?? "";
      if (aWord.toLowerCase() === bWord.toLowerCase()) {
        dp[i]![j] = 1 + (dp[i + 1]?.[j + 1] ?? 0);
      } else {
        dp[i]![j] = Math.max(dp[i + 1]?.[j] ?? 0, dp[i]?.[j + 1] ?? 0);
      }
    }
  }

  const originalTokens: DiffToken[] = [];
  const tailoredTokens: DiffToken[] = [];

  let i = 0;
  let j = 0;
  while (i < m && j < n) {
    const aWord = a[i] ?? "";
    const bWord = b[j] ?? "";
    if (aWord.toLowerCase() === bWord.toLowerCase()) {
      originalTokens.push({ text: aWord, type: "equal" });
      tailoredTokens.push({ text: bWord, type: "equal" });
      i += 1;
      j += 1;
    } else if ((dp[i + 1]?.[j] ?? 0) >= (dp[i]?.[j + 1] ?? 0)) {
      originalTokens.push({
        text: aWord,
        type: /^\s+$/.test(aWord) ? "equal" : "removed",
      });
      i += 1;
    } else {
      tailoredTokens.push({
        text: bWord,
        type: /^\s+$/.test(bWord) ? "equal" : "added",
      });
      j += 1;
    }
  }

  while (i < m) {
    const aWord = a[i] ?? "";
    originalTokens.push({
      text: aWord,
      type: /^\s+$/.test(aWord) ? "equal" : "removed",
    });
    i += 1;
  }

  while (j < n) {
    const bWord = b[j] ?? "";
    tailoredTokens.push({
      text: bWord,
      type: /^\s+$/.test(bWord) ? "equal" : "added",
    });
    j += 1;
  }

  return { originalTokens, tailoredTokens };
}
