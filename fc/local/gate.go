// Run inside the daemon container under tini -g. Database migrations run separately.
package main

import (
	"bufio"
	"context"
	"encoding/json"
	"fmt"
	"io"
	"log"
	"net/http"
	"net/http/httputil"
	"net/url"
	"os"
	"os/exec"
	"strings"
	"time"
)

const target = "http://127.0.0.1:5004"
const plugin = "langgenius/openai_api_compatible"
const payload = `{"data":{"provider":"openai_api_compatible","model_type":"llm","model":"probe","credentials":{"mode":"chat","context_size":"4096","max_tokens_to_sample":"512"}}}`

func validSchema(body io.Reader) bool {
	s := bufio.NewScanner(io.LimitReader(body, 1<<20))
	s.Buffer(make([]byte, 4096), 1<<20)
	for s.Scan() {
		line := strings.TrimSpace(strings.TrimPrefix(s.Text(), "data:"))
		if line == "" || strings.HasPrefix(line, ":") {
			continue
		}
		var v struct {
			Code *int
			Data struct {
				Schema struct{ Model string } `json:"model_schema"`
			}
		}
		return json.Unmarshal([]byte(line), &v) == nil && v.Code != nil && *v.Code == 0 && v.Data.Schema.Model == "probe"
	}
	return false
}

func check(tenant, key string) bool {
	ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
	defer cancel()
	req, err := http.NewRequestWithContext(ctx, "POST", target+"/plugin/"+url.PathEscape(tenant)+"/dispatch/model/schema", strings.NewReader(payload))
	if err != nil {
		return false
	}
	req.Header.Set("Content-Type", "application/json")
	req.Header.Set("X-Plugin-ID", plugin)
	req.Header.Set("X-Api-Key", key)
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return false
	}
	defer resp.Body.Close()
	return resp.StatusCode == 200 && validSchema(resp.Body)
}

func handler(ready <-chan struct{}, proxy http.Handler, timeout time.Duration) http.Handler {
	return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
		if r.URL.Path == "/readyz" {
			select {
			case <-ready:
				w.WriteHeader(200)
			default:
				w.WriteHeader(503)
			}
			return
		}
		timer := time.NewTimer(timeout)
		defer timer.Stop()
		select {
		case <-ready:
			proxy.ServeHTTP(w, r)
		case <-r.Context().Done():
			return
		case <-timer.C:
			w.Header().Set("Retry-After", "3")
			http.Error(w, "plugin startup timeout", 503)
		}
	})
}

func main() {
	tenant, key := os.Getenv("PROBE_TENANT"), os.Getenv("SERVER_KEY")
	if tenant == "" || key == "" {
		log.Fatal("PROBE_TENANT and SERVER_KEY required")
	}
	start := time.Now()
	ready := make(chan struct{})
	u, _ := url.Parse(target)
	proxy := httputil.NewSingleHostReverseProxy(u)
	proxy.FlushInterval = -1
	// Preserve the external listener before setting the child daemon's port.
	port := os.Getenv("SERVER_PORT")
	if port == "" {
		port = "5002"
	}
	srv := http.Server{Addr: ":" + port, Handler: handler(ready, proxy, 30*time.Second), ReadHeaderTimeout: 5 * time.Second}
	go func() { log.Fatal(srv.ListenAndServe()) }()
	if err := os.Setenv("SERVER_PORT", "5004"); err != nil {
		log.Fatal(err)
	}
	child := exec.Command("/app/main")
	child.Stdout, child.Stderr = os.Stdout, os.Stderr
	if err := child.Start(); err != nil {
		log.Fatal(err)
	}
	go func() {
		for i := 1; ; i++ {
			if check(tenant, key) {
				log.Printf("schema ready after %v (%d attempts)", time.Since(start), i)
				close(ready)
				return
			}
			if time.Since(start) > 60*time.Second {
				log.Fatal("plugin readiness failed")
			}
			time.Sleep(300 * time.Millisecond)
		}
	}()
	if err := child.Wait(); err != nil {
		log.Fatal(fmt.Errorf("daemon exit: %w", err))
	}
}
