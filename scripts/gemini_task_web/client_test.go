package main

import (
	"context"
	"errors"
	"testing"

	"github.com/Mag1cFall/Gemini-Web2API/internal/gemini"
)

const endpoint = "https://mac.example.invalid/mcp"

type fakeClient struct {
	models []gemini.Model
	apps   []gemini.CustomApp
	bound  gemini.CustomApp
	calls  []gemini.GenerateRequest
	label  string
	err    error
	usage  gemini.UsageInfo
}

func fixture() (*fakeClient, query) {
	return &fakeClient{
		models: []gemini.Model{
			{ID: "gemini-neon", DisplayName: "Neon"},
			{ID: "gemini-neon-task", DisplayName: "Neon Task", Feature: gemini.FeatureTask, ThinkingLevels: []gemini.ThinkingLevel{gemini.ThinkingLow}},
		},
		apps: []gemini.CustomApp{
			{Name: "Mac", ID: "other", URL: "https://other.example.invalid/mcp", State: 1, OAuth: true},
			{Name: "Mac 2", ID: "this", URL: endpoint, State: 1, OAuth: true},
		},
		label: "Neon High",
	}, query{Command: "run", Model: "neon", Effort: "high", Endpoint: endpoint, Prompt: "test"}
}

func (f *fakeClient) Models() []gemini.Model { return f.models }
func (f *fakeClient) ChatThinkingLevels(m gemini.Model) []gemini.ThinkingLevel {
	if m.ID != "gemini-neon-task" {
		return nil
	}
	return []gemini.ThinkingLevel{gemini.ThinkingLow, gemini.ThinkingMedium, gemini.ThinkingHigh}
}
func (f *fakeClient) FetchUsage(context.Context) (gemini.UsageInfo, error)       { return f.usage, nil }
func (f *fakeClient) ListCustomApps(context.Context) ([]gemini.CustomApp, error) { return f.apps, nil }
func (f *fakeClient) SetLocalMCPApp(app gemini.CustomApp)                        { f.bound = app }
func (f *fakeClient) Stream(_ context.Context, req gemini.GenerateRequest, emit func(gemini.Event) error) error {
	f.calls = append(f.calls, req)
	for _, e := range []gemini.Event{
		{Kind: gemini.EventMetadata, Metadata: &gemini.EventMetadataData{ModelName: f.label, ControlToken: "secret"}},
		{Kind: gemini.EventThought, Delta: "private"},
		{Kind: gemini.EventMCPTool, Delta: "get_config"},
		{Kind: gemini.EventText, Snapshot: "draft"},
		{Kind: gemini.EventText, Snapshot: "done"},
		{Kind: gemini.EventDone, FinishReason: gemini.FinishStop},
	} {
		if err := emit(e); err != nil {
			return err
		}
	}
	return f.err
}

func TestNeonHigh(t *testing.T) {
	f, q := fixture()
	out, err := execute(context.Background(), f, q)
	if err != nil || f.bound.ID != "this" || len(f.calls) != 1 {
		t.Fatalf("%v %+v", err, out)
	}
	r := f.calls[0]
	if r.Model != "gemini-neon-task-local" || !r.ThinkingExplicit || r.ThinkingLevel != gemini.ThinkingHigh || r.Feature != gemini.FeatureTask || r.Prompt != "test" {
		t.Fatalf("bad request: %+v", r)
	}
	if out.Text != "done" || out.Label != "Neon High" || out.Verification != "matched" || len(out.Tools) != 1 {
		t.Fatalf("bad result: %+v", out)
	}
}
func TestRefuseBeforeSending(t *testing.T) {
	for _, test := range []struct {
		name   string
		change func(*fakeClient, *query)
	}{
		{"wrong host", func(f *fakeClient, q *query) { q.Endpoint = "https://missing.example.invalid/mcp" }},
		{"disconnected", func(f *fakeClient, q *query) { f.apps[1].State = 0 }},
		{"not OAuth", func(f *fakeClient, q *query) { f.apps[1].OAuth = false }},
		{"ambiguous", func(f *fakeClient, q *query) { f.apps = append(f.apps, f.apps[1]) }},
		{"missing model", func(f *fakeClient, q *query) { q.Model = "carbon" }},
		{"no high", func(f *fakeClient, q *query) { f.models[1].ID = "gemini-4-neon-task" }},
		{"quota", func(f *fakeClient, q *query) { f.usage.Weekly = &gemini.UsageWindow{UsedRatio: 1} }},
	} {
		t.Run(test.name, func(t *testing.T) {
			f, q := fixture()
			test.change(f, &q)
			if _, err := execute(context.Background(), f, q); err == nil || len(f.calls) != 0 {
				t.Fatal("unsafe request")
			}
		})
	}
}
func TestEvidence(t *testing.T) {
	for _, v := range []struct{ label, want string }{{"Neon", "unknown"}, {"", "unknown"}, {"Neon Low", "mismatch"}, {"Helium High", "mismatch"}, {"4 Neon High", "matched"}} {
		t.Run(v.label, func(t *testing.T) {
			f, q := fixture()
			f.label = v.label
			out, _ := execute(context.Background(), f, q)
			if out.Verification != v.want {
				t.Fatalf("got %+v", out)
			}
		})
	}
}
func TestDryRunAndNoRetry(t *testing.T) {
	f, q := fixture()
	q.DryRun = true
	if _, err := execute(context.Background(), f, q); err != nil || len(f.calls) != 0 {
		t.Fatal(err)
	}
	q.DryRun = false
	f.err = errors.New("sensitive")
	if _, err := execute(context.Background(), f, q); err == nil || len(f.calls) != 1 {
		t.Fatal("retried or ignored failure")
	}
}
