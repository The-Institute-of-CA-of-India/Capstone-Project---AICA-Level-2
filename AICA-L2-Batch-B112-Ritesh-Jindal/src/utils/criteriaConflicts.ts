import type { CriteriaConflict, JobCriteria, QualificationGroup } from '../types';

function norm(input: string | null | undefined): string {
  return (input || '')
    .toLowerCase()
    .replace(/[^a-z0-9\s]/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function textMatchesValue(candidateText: string, targetValue: string): boolean {
  const a = norm(candidateText);
  const b = norm(targetValue);
  if (!a || !b) return false;
  if (a === b || a.includes(b) || b.includes(a)) return true;
  const bTokens = b.split(' ').filter((t) => t.length >= 2);
  if (bTokens.length === 0) return false;
  const aSet = new Set(a.split(' '));
  const overlap = bTokens.filter((t) => aSet.has(t)).length;
  return overlap >= Math.max(1, Math.ceil(bTokens.length * 0.6));
}

function parseQualGroupFromJdValue(jdValue: string, idPrefix: string): QualificationGroup {
  const hasAllOf = /\band\b|\+/i.test(jdValue) && !/\bor\b|\//i.test(jdValue);
  const items = jdValue
    .split(/\s*(?:,|;|\/|\bor\b|\band\b|\+)\s*/i)
    .map((s) => s.trim())
    .filter(Boolean);
  return {
    id: `${idPrefix}-${Date.now().toString(36)}`,
    label: jdValue.trim(),
    requirementType: 'mandatory',
    matchMode: hasAllOf ? 'all_of' : 'any_one_of',
    items: items.length > 0 ? items : [jdValue.trim()],
    source: 'jd',
  };
}

/**
 * Applies a recruiter's explicit conflict resolution using criterion IDs first
 * (falling back to text matching only if an ID list was omitted).
 * - "keep_manual": removes conflicting JD criteria so manual entry wins cleanly without duplicates.
 * - "use_jd": removes ONLY the affected manual criteria (preserving unrelated manual criteria)
 *   and retains/adds the JD criterion.
 */
export function applyConflictResolution(
  criteria: JobCriteria,
  conflict: CriteriaConflict,
  choice: 'use_jd' | 'keep_manual'
): JobCriteria {
  const manualIds = new Set(conflict.manualCriterionIds || []);
  const jdIds = new Set(conflict.jdCriterionIds || []);

  if (conflict.field === 'location') {
    if (choice === 'use_jd') {
      return {
        ...criteria,
        location: {
          ...criteria.location,
          enabled: Boolean(conflict.jdValue.trim()),
          jobCity: conflict.jdValue.trim(),
        },
      };
    }
    // Keep manual location untouched
    return criteria;
  }

  if (conflict.field === 'qualifications') {
    if (choice === 'keep_manual') {
      const nextQuals = criteria.qualifications.filter((q) => {
        if (jdIds.size > 0) return !jdIds.has(q.id);
        if (q.source !== 'jd') return true;
        return !textMatchesValue(`${q.label} ${(q.items || []).join(' ')}`, conflict.jdValue);
      });
      return { ...criteria, qualifications: nextQuals };
    }

    // choice === 'use_jd': remove ONLY affected manual qualification groups
    const remaining = criteria.qualifications.filter((q) => {
      if (manualIds.size > 0) return !manualIds.has(q.id);
      if (q.source !== 'manual') return true;
      return !textMatchesValue(`${q.label} ${(q.items || []).join(' ')}`, conflict.manualValue);
    });

    const hasJdGroup = remaining.some(
      (q) =>
        (jdIds.size > 0 && jdIds.has(q.id)) ||
        (q.source === 'jd' && textMatchesValue(`${q.label} ${(q.items || []).join(' ')}`, conflict.jdValue))
    );

    const nextQuals = hasJdGroup
      ? remaining
      : [...remaining, parseQualGroupFromJdValue(conflict.jdValue, 'jd-qual-resolved')];

    return { ...criteria, qualifications: nextQuals };
  }

  if (conflict.field === 'experience') {
    if (choice === 'keep_manual') {
      const nextExp = criteria.experienceRequirements.filter((e) => {
        if (jdIds.size > 0) return !jdIds.has(e.id);
        if (e.source !== 'jd') return true;
        return !textMatchesValue(e.text, conflict.jdValue);
      });
      return { ...criteria, experienceRequirements: nextExp };
    }

    const remaining = criteria.experienceRequirements.filter((e) => {
      if (manualIds.size > 0) return !manualIds.has(e.id);
      if (e.source !== 'manual') return true;
      return !textMatchesValue(e.text, conflict.manualValue);
    });

    const hasJdExp = remaining.some(
      (e) => (jdIds.size > 0 && jdIds.has(e.id)) || (e.source === 'jd' && textMatchesValue(e.text, conflict.jdValue))
    );

    const nextExp = hasJdExp
      ? remaining
      : [
          ...remaining,
          {
            id: `jd-exp-resolved-${Date.now().toString(36)}`,
            text: conflict.jdValue.trim(),
            priority: 'required' as const,
            source: 'jd' as const,
          },
        ];

    return { ...criteria, experienceRequirements: nextExp };
  }

  if (conflict.field === 'skills') {
    if (choice === 'keep_manual') {
      const nextSkills = criteria.skills.filter((s) => {
        if (jdIds.size > 0) return !jdIds.has(s.id);
        if (s.source !== 'jd') return true;
        return !textMatchesValue(s.name, conflict.jdValue);
      });
      return { ...criteria, skills: nextSkills };
    }

    const remaining = criteria.skills.filter((s) => {
      if (manualIds.size > 0) return !manualIds.has(s.id);
      if (s.source !== 'manual') return true;
      return !textMatchesValue(s.name, conflict.manualValue);
    });

    const hasJdSkill = remaining.some(
      (s) => (jdIds.size > 0 && jdIds.has(s.id)) || (s.source === 'jd' && textMatchesValue(s.name, conflict.jdValue))
    );

    const nextSkills = hasJdSkill
      ? remaining
      : [
          ...remaining,
          {
            id: `jd-skill-resolved-${Date.now().toString(36)}`,
            name: conflict.jdValue.trim(),
            priority: 'required' as const,
            source: 'jd' as const,
          },
        ];

    return { ...criteria, skills: nextSkills };
  }

  return criteria;
}
