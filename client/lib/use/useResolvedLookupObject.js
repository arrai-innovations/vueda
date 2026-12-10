/**
 * @module use/useResolvedLookupObject
 * @description Fetches and reactively tracks a single object via the injected lookup context, cancelling in-flight
 *  requests when parameters change or the scope is disposed.
 */
import { assignReactiveObject, useLoadingError } from "@arrai-innovations/reactive-helpers";
import { LookupContextSymbol } from "@vueda/utils/symbols.js";
import isEqual from "lodash-es/isEqual.js";
import { effectScope, inject, onScopeDispose, reactive, readonly, toRaw, toRef, watch } from "vue";

/**
 * @typedef {object} ResolvedLookupRawInstance
 * @property {{[prop:string]: any}} object - The resolved object.
 @property {import('vue').EffectScope} effectScope - The effect scope for the instance.
 */

/**
 * @typedef {import('vue').Reactive<(
 *     import('@arrai-innovations/reactive-helpers').LoadingErrorStatus &
 *     ResolvedLookupRawInstance
 * )>} ResolvedLookupInstance
 *
 */

/**
 * Resolves a single object by pk via the parent lookup context, reactively tracking loading and error state.
 *
 * The object always belongs to the current app, model, and pk. When any parameter changes, the composable cancels the
 * previous request and ignores its result. When the app, the model, or the pk becomes empty, it clears `object` and
 * `loading`. When the current request fails, it clears `object` and sets `error`. It also cancels its request when its
 * scope is disposed.
 *
 * @param {import('vue').Ref<string>|string} app
 * @param {import('vue').Ref<string>|string} model
 * @param {import('vue').Ref<string>|string} pk
 * @param {import('vue').Ref<string[]>|string[]} fields
 * @param {import('vue').Ref<string[]>|string[]} expand
 * @returns {ResolvedLookupInstance}
 */
export function useResolvedLookupObject(app, model, pk, fields, expand) {
    const es = effectScope();
    return es.run(() => {
        const loadingError = useLoadingError();
        const lookup = inject(LookupContextSymbol);
        const internalState = reactive({
            app,
            model,
            pk,
            fields,
            expand,
            object: {},
        });
        const returnObject = reactive({
            loading: loadingError.loading,
            error: loadingError.error,
            errored: loadingError.errored,
            clearError: loadingError.clearError,
            object: readonly(toRef(internalState, "object")),
            effectScope: es,
        });

        let inflightRequest = null;

        const cancelInflightRequest = () => {
            const request = inflightRequest;
            inflightRequest = null;
            request?.cancel?.("Parameters changed, lookup cancelled")?.catch?.((err) => {
                console.warn("[useResolvedLookupObject] Error cancelling inflight request:", err);
            });
        };
        onScopeDispose(cancelInflightRequest);

        watch(
            [
                () => toRaw(internalState.app),
                () => toRaw(internalState.model),
                () => toRaw(internalState.pk),
                () => toRaw(internalState.fields),
                () => toRaw(internalState.expand),
            ],
            async ([a, m, id, f, e], [oldA, oldM, oldId, oldF, oldE] = []) => {
                // a new fields or expand array with the same contents triggers the watch; skip it only
                // when the object it names is unchanged too
                if (a === oldA && m === oldM && id === oldId && isEqual(oldF, f) && isEqual(oldE, e)) {
                    return;
                }
                cancelInflightRequest();
                if (!a || !m || !id) {
                    assignReactiveObject(internalState.object, {});
                    loadingError.clearLoading();
                    return;
                }

                const request = lookup.requestObject(a, m, id, f, e);
                inflightRequest = request;
                loadingError.setLoading();
                loadingError.clearError();
                let result;
                try {
                    result = await request;
                } catch (err) {
                    if (inflightRequest !== request) {
                        return;
                    }
                    inflightRequest = null;
                    assignReactiveObject(internalState.object, {});
                    loadingError.setError(err);
                    console.error("[useResolvedLookupObject] Error resolving lookup object:", err);
                    loadingError.clearLoading();
                    return;
                }
                if (inflightRequest !== request) {
                    return;
                }
                inflightRequest = null;
                if (result && (Array.isArray(result) || typeof result === "object")) {
                    assignReactiveObject(internalState.object, result);
                } else {
                    assignReactiveObject(internalState.object, {});
                }
                loadingError.clearLoading();
            },
            { immediate: true },
        );

        return returnObject;
    });
}
