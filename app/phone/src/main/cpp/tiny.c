// Connects TinyASR to Java.
#define _GNU_SOURCE
#include <jni.h>
#include <sched.h>
#include <stdio.h>
#include "tinyasr.h"

// Keeps the calling thread on the fastest cores, as tinyasr.h advises. Returns how many there are.
JNIEXPORT jint JNICALL Java_cadence_phone_Tiny_pin(JNIEnv *env, jclass c) {
    int cap[64], n = 0, max = 0, big = 0;
    for (; n < 64; n++) {
        char path[64];
        snprintf(path, sizeof path, "/sys/devices/system/cpu/cpu%d/cpu_capacity", n);
        FILE *f = fopen(path, "r");
        if (!f) break;
        if (fscanf(f, "%d", &cap[n]) != 1) cap[n] = 0;
        fclose(f);
        if (cap[n] > max) max = cap[n];
    }
    cpu_set_t set;
    CPU_ZERO(&set);
    for (int i = 0; i < n; i++) if (max > 0 && cap[i] * 10 >= max * 9) { CPU_SET(i, &set); big++; }
    if (big) sched_setaffinity(0, sizeof set, &set);
    return big;
}

JNIEXPORT jlong JNICALL Java_cadence_phone_Tiny_load(JNIEnv *env, jclass c, jstring model, jstring vad, jint threads) {
    char err[500] = "";
    const char *m = (*env)->GetStringUTFChars(env, model, 0), *v = (*env)->GetStringUTFChars(env, vad, 0);
    tinyasr_models *models = tinyasr_load_file(m, v, err, sizeof err);
    if (models) tinyasr_set_threads(models, threads);
    else (*env)->ThrowNew(env, (*env)->FindClass(env, "java/lang/RuntimeException"), err);
    return (jlong) models;
}

JNIEXPORT void JNICALL Java_cadence_phone_Tiny_unload(JNIEnv *env, jclass c, jlong models) { tinyasr_free((void *) models); }

JNIEXPORT jlong JNICALL Java_cadence_phone_Tiny_open(JNIEnv *env, jclass c, jlong models, jstring lang) {
    char err[500] = "";
    tinyasr_session *s = tinyasr_session_new((void *) models, (*env)->GetStringUTFChars(env, lang, 0), 0, 0, 0 /* low_cpu (D98) */, err, sizeof err);
    if (!s) (*env)->ThrowNew(env, (*env)->FindClass(env, "java/lang/RuntimeException"), err);
    return (jlong) s;
}

// Bytes, not a String: JNI strings are not real UTF-8.
JNIEXPORT jbyteArray JNICALL Java_cadence_phone_Tiny_push(JNIEnv *env, jclass c, jlong s, jfloatArray audio) {
    jsize n = (*env)->GetArrayLength(env, audio);
    jfloat *a = (*env)->GetFloatArrayElements(env, audio, 0);
    const char *json = tinyasr_session_push((void *) s, a, n);
    (*env)->ReleaseFloatArrayElements(env, audio, a, JNI_ABORT);
    if (!json) json = "[]";
    jsize len = __builtin_strlen(json);
    jbyteArray out = (*env)->NewByteArray(env, len);
    (*env)->SetByteArrayRegion(env, out, 0, len, (const jbyte *) json);
    return out;
}

JNIEXPORT void JNICALL Java_cadence_phone_Tiny_close(JNIEnv *env, jclass c, jlong s) { tinyasr_session_free((void *) s); }
