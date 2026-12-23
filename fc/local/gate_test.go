package main

import (
	"net/http"
	"net/http/httptest"
	"strings"
	"testing"
	"time"
)

func TestSchema(t *testing.T) {
	for _, input := range []string{`{"code":-500}`, `{"code":0,"data":{}}`, `{"status":"ok"}`, `data: {"code":0,"data":{"model_schema":{"model":"wrong"}}}`} {
		if validSchema(strings.NewReader(input)) {
			t.Fatal(input)
		}
	}
	if !validSchema(strings.NewReader(": ping\n\ndata: " + `{"code":0,"data":{"model_schema":{"model":"probe"}}}`)) {
		t.Fatal("expected schema")
	}
}
func TestWait(t *testing.T) {
	ready := make(chan struct{})
	calls := 0
	h := handler(ready, http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) { calls++; w.WriteHeader(201) }), 20*time.Millisecond)
	check := func(path string, want int) {
		t.Helper()
		w := httptest.NewRecorder()
		h.ServeHTTP(w, httptest.NewRequest("POST", path, nil))
		if w.Code != want {
			t.Fatalf("%s got %d want %d", path, w.Code, want)
		}
	}
	check("/readyz", 503)
	check("/dispatch", 503)
	if calls != 0 {
		t.Fatal("request leaked before ready")
	}
	close(ready)
	check("/readyz", 200)
	check("/dispatch", 201)
	if calls != 1 {
		t.Fatal("duplicate dispatch")
	}
}
