import { useState, useEffect, useCallback, useRef } from 'react';
import { annotationsAPI } from '../api/client';
import type { Annotation, AnnotationSummary, HumanVerdict } from '../types';

const ANNOTATOR_NAME_KEY = 'agentlens_annotator_name';

export function annotationKey(testrailId: number, iteration: number, criterionIndex: number): string {
  return `${testrailId}_${iteration}_${criterionIndex}`;
}

interface UseAnnotationsParams {
  runId: string;
  isCompleted: boolean;
}

interface UseAnnotationsReturn {
  annotations: Map<string, Annotation>;
  summary: AnnotationSummary | null;
  loading: boolean;
  error: string | null;
  annotatorName: string;
  setAnnotatorName: (name: string) => void;
  saveAnnotation: (params: {
    testrailId: number;
    iteration: number;
    criterionIndex: number;
    humanVerdict: HumanVerdict;
    notes?: string;
  }) => Promise<Annotation | null>;
  deleteAnnotation: (testrailId: number, iteration: number, criterionIndex: number) => Promise<boolean>;
  savingKeys: Set<string>;
  errorKeys: Set<string>;
}

export function useAnnotations({ runId, isCompleted }: UseAnnotationsParams): UseAnnotationsReturn {
  const mountedRef = useRef(true);
  useEffect(() => {
    return () => { mountedRef.current = false; };
  }, []);

  const [annotations, setAnnotations] = useState<Map<string, Annotation>>(new Map());
  const [summary, setSummary] = useState<AnnotationSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [annotatorName, setAnnotatorNameState] = useState<string>(() => {
    try {
      return localStorage.getItem(ANNOTATOR_NAME_KEY) || '';
    } catch {
      return '';
    }
  });
  const [savingKeys, setSavingKeys] = useState<Set<string>>(new Set());
  const [errorKeys, setErrorKeys] = useState<Set<string>>(new Set());

  const setAnnotatorName = useCallback((name: string) => {
    const trimmed = name.slice(0, 100);
    setAnnotatorNameState(trimmed);
    try {
      localStorage.setItem(ANNOTATOR_NAME_KEY, trimmed);
    } catch {
      /* graceful degradation */
    }
  }, []);

  // Fetch annotations on mount
  useEffect(() => {
    if (!isCompleted) {
      setLoading(false);
      return;
    }

    const fetchData = async (): Promise<void> => {
      setLoading(true);
      setError(null);
      try {
        const [annotationList, summaryData] = await Promise.all([
          annotationsAPI.list(runId),
          annotationsAPI.summary(runId),
        ]);
        const map = new Map<string, Annotation>();
        annotationList.forEach((a) =>
          map.set(annotationKey(a.testrail_id, a.iteration, a.criterion_index), a)
        );
        setAnnotations(map);
        setSummary(summaryData);
      } catch {
        setError('Failed to load annotations.');
      } finally {
        setLoading(false);
      }
    };

    fetchData();
  }, [runId, isCompleted]);

  const saveAnnotation = useCallback(
    async (params: {
      testrailId: number;
      iteration: number;
      criterionIndex: number;
      humanVerdict: HumanVerdict;
      notes?: string;
    }): Promise<Annotation | null> => {
      const trimmedName = annotatorName.trim();

      const key = annotationKey(params.testrailId, params.iteration, params.criterionIndex);

      // Add to saving set
      setSavingKeys((prev) => new Set(prev).add(key));
      // Clear any previous error for this key
      setErrorKeys((prev) => {
        const next = new Set(prev);
        next.delete(key);
        return next;
      });

      try {
        const result = await annotationsAPI.create(runId, {
          testrail_id: params.testrailId,
          iteration: params.iteration,
          criterion_index: params.criterionIndex,
          human_verdict: params.humanVerdict,
          notes: params.notes?.trim() || undefined,
          annotator_name: trimmedName,
        });

        // Update annotations map
        setAnnotations((prev) => {
          const next = new Map(prev);
          next.set(key, result);
          return next;
        });

        // Refresh summary in background
        annotationsAPI.summary(runId).then(setSummary).catch(() => {
          /* non-critical */
        });

        return result;
      } catch {
        // Mark as error
        setErrorKeys((prev) => new Set(prev).add(key));
        // Auto-clear error after 3 seconds
        setTimeout(() => {
          if (!mountedRef.current) return;
          setErrorKeys((prev) => {
            const next = new Set(prev);
            next.delete(key);
            return next;
          });
        }, 3000);
        return null;
      } finally {
        setSavingKeys((prev) => {
          const next = new Set(prev);
          next.delete(key);
          return next;
        });
      }
    },
    [runId, annotatorName]
  );

  const deleteAnnotation = useCallback(
    async (testrailId: number, iteration: number, criterionIndex: number): Promise<boolean> => {
      const key = annotationKey(testrailId, iteration, criterionIndex);
      const existing = annotations.get(key);
      if (!existing) return false;

      setSavingKeys((prev) => new Set(prev).add(key));

      try {
        await annotationsAPI.delete(runId, existing.id);

        setAnnotations((prev) => {
          const next = new Map(prev);
          next.delete(key);
          return next;
        });

        // Refresh summary
        annotationsAPI.summary(runId).then(setSummary).catch(() => {
          /* non-critical */
        });

        return true;
      } catch {
        setErrorKeys((prev) => new Set(prev).add(key));
        setTimeout(() => {
          if (!mountedRef.current) return;
          setErrorKeys((prev) => {
            const next = new Set(prev);
            next.delete(key);
            return next;
          });
        }, 3000);
        return false;
      } finally {
        setSavingKeys((prev) => {
          const next = new Set(prev);
          next.delete(key);
          return next;
        });
      }
    },
    [runId, annotations]
  );

  return {
    annotations,
    summary,
    loading,
    error,
    annotatorName,
    setAnnotatorName,
    saveAnnotation,
    deleteAnnotation,
    savingKeys,
    errorKeys,
  };
}
