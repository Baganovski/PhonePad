(function (root) {
  function isSpacerOnly(text) {
    return Boolean(text) && !String(text).trim();
  }

  function usableTypeBase(text) {
    return text && !isSpacerOnly(text) ? text : "";
  }

  function stripLeadingDictationSpace(text, base) {
    if (!text) {
      return "";
    }
    if (!usableTypeBase(base) && /^\s/.test(text) && text.trim()) {
      return text.replace(/^\s+/, "");
    }
    return text;
  }

  function foldDictation(text) {
    return String(text || "")
      .normalize("NFKC")
      .toLowerCase()
      .replace(/[^\p{L}\p{N}]+/gu, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  function spacingOnlyVariant(a, b) {
    return String(a || "").replace(/\s+/g, " ").trim() === String(b || "").replace(/\s+/g, " ").trim();
  }

  function revisionScore(text) {
    const value = String(text || "");
    const capitals = (value.match(/\p{Lu}/gu) || []).length;
    const punctuation = (value.match(/[^\p{L}\p{N}\s]/gu) || []).length;
    return capitals + punctuation * 2;
  }

  function richerRevision(candidate, committed) {
    return revisionScore(candidate) >= revisionScore(committed) ? candidate : committed;
  }

  function foldedStartsWith(full, prefix) {
    if (!prefix) {
      return true;
    }
    return full === prefix || full.startsWith(prefix);
  }

  function normalizeDictation(candidate, committed) {
    const committedText = committed || "";
    let text = candidate == null ? "" : String(candidate);
    if (!text || isSpacerOnly(text)) {
      return committedText;
    }
    text = stripLeadingDictationSpace(text, committedText);
    if (!committedText) {
      return text;
    }
    if (text === committedText) {
      return committedText;
    }
    if (text.trim() === committedText.trim()) {
      return committedText;
    }
    if (committedText && /^\s/.test(text) && text.trim()) {
      text = text.replace(/^\s+/, "");
    }

    const trimmedText = text.replace(/^\s+/, "");
    const trimmedCommitted = committedText.trim();
    const foldedText = foldDictation(trimmedText);
    const foldedCommitted = foldDictation(trimmedCommitted);

    if (foldedText && foldedText === foldedCommitted) {
      if (spacingOnlyVariant(trimmedText, trimmedCommitted)) {
        return committedText;
      }
      return richerRevision(trimmedText, committedText);
    }

    if (text.startsWith(committedText)) {
      return text;
    }
    if (trimmedText.startsWith(committedText)) {
      return committedText + trimmedText.slice(committedText.length);
    }
    if (trimmedCommitted && trimmedText.startsWith(trimmedCommitted)) {
      const suffix = trimmedText.slice(trimmedCommitted.length);
      if (!suffix) {
        return committedText;
      }
      return committedText.replace(/\s+$/, "") + suffix;
    }
    if (foldedCommitted && foldedStartsWith(foldedText, foldedCommitted) && foldedText !== foldedCommitted) {
      return trimmedText;
    }

    if (
      committedText.endsWith(text) ||
      committedText.endsWith(trimmedText) ||
      trimmedCommitted.endsWith(trimmedText) ||
      (foldedText && foldedCommitted.endsWith(foldedText))
    ) {
      return committedText;
    }

    if (committedText.startsWith(text) && committedText.length > text.length) {
      return committedText.length - text.length === 1 ? text : committedText;
    }
    if (
      trimmedCommitted.startsWith(trimmedText) &&
      trimmedCommitted.length > trimmedText.length
    ) {
      return trimmedCommitted.length - trimmedText.length === 1
        ? trimmedText
        : committedText;
    }
    if (foldedText && foldedCommitted.startsWith(foldedText) && foldedCommitted.length > foldedText.length) {
      return foldedCommitted.length - foldedText.length === 1 ? trimmedText : committedText;
    }

    const join =
      committedText && !/\s$/.test(committedText) && !/^\s/.test(text) ? " " : "";
    return committedText + join + trimmedText;
  }

  function composedFrom(live, composingBase) {
    if (!live) {
      return "";
    }
    return normalizeDictation(live, composingBase || "");
  }

  function isRedundantDictationSource(source, current) {
    const phrase = String(source || "").trim();
    const sentence = String(current || "").trim();
    if (!phrase) {
      return true;
    }
    if (!sentence) {
      return false;
    }
    if (sentence === phrase || sentence.endsWith(phrase)) {
      return true;
    }
    const foldedPhrase = foldDictation(phrase);
    const foldedSentence = foldDictation(sentence);
    if (!foldedPhrase) {
      return true;
    }
    if (foldedSentence === foldedPhrase) {
      return spacingOnlyVariant(phrase, sentence) || revisionScore(phrase) < revisionScore(sentence);
    }
    if (foldedSentence.endsWith(foldedPhrase)) {
      return true;
    }
    if (sentence.startsWith(phrase) && phrase.length < sentence.length) {
      return sentence.length - phrase.length !== 1;
    }
    if (foldedSentence.startsWith(foldedPhrase) && foldedPhrase.length < foldedSentence.length) {
      return foldedSentence.length - foldedPhrase.length !== 1;
    }
    return false;
  }

  function mergeDictationSources(sources, committed) {
    let next = committed || "";
    (sources || []).forEach((source) => {
      if (!source || isSpacerOnly(source) || isRedundantDictationSource(source, next)) {
        return;
      }
      next = normalizeDictation(source, next);
    });
    return next || committed || "";
  }

  const api = {
    isSpacerOnly,
    usableTypeBase,
    stripLeadingDictationSpace,
    foldDictation,
    normalizeDictation,
    composedFrom,
    mergeDictationSources,
    isRedundantDictationSource,
  };

  root.PhonePadDictation = api;
  if (typeof module !== "undefined" && module.exports) {
    module.exports = api;
  }
})(typeof globalThis !== "undefined" ? globalThis : this);
