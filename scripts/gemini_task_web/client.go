package main

import (
	"context"
	"encoding/json"
	"errors"
	"fmt"
	"os"
	"os/signal"
	"slices"
	"strings"
	"syscall"
	"time"
	"unicode/utf8"

	"github.com/Mag1cFall/Gemini-Web2API/internal/auth"
	"github.com/Mag1cFall/Gemini-Web2API/internal/gemini"
)

type query struct {
	Command, State, Endpoint, Model, Effort, Prompt string
	DryRun                                          bool `json:"dry_run"`
}

type result struct {
	Error        string              `json:"error,omitempty"`
	Status       string              `json:"status"`
	Models       map[string][]string `json:"models,omitempty"`
	Usage        *gemini.UsageInfo   `json:"usage,omitempty"`
	App          string              `json:"app,omitempty"`
	Label        string              `json:"reported_model,omitempty"`
	Verification string              `json:"verification,omitempty"`
	Tools        []string            `json:"tools,omitempty"`
	Text         string              `json:"text,omitempty"`
	RetryAt      *time.Time          `json:"retry_at,omitempty"`
}

type client interface {
	Models() []gemini.Model
	ChatThinkingLevels(gemini.Model) []gemini.ThinkingLevel
	ListCustomApps(context.Context) ([]gemini.CustomApp, error)
	SetLocalMCPApp(gemini.CustomApp)
	FetchUsage(context.Context) (gemini.UsageInfo, error)
	Stream(context.Context, gemini.GenerateRequest, func(gemini.Event) error) error
}

func connect(ctx context.Context, q query) (*gemini.Client, error) {
	file, err := auth.Load(q.State)
	if err != nil {
		return nil, errors.New("invalid storage state; sign in again")
	}
	account := file.Account()
	if account.Disabled || account.ProxyURL != "" {
		return nil, errors.New("disabled or proxied profile is not supported")
	}
	account.Source.Save = nil
	account.Source.DisableTelemetry = true
	c, err := gemini.NewClient(account.Source, "", true)
	if err != nil {
		return nil, errors.New("cannot initialize Gemini Web client")
	}
	if err = c.Init(ctx); err != nil {
		return nil, remoteError(err)
	}
	if state := c.AbuseStatus(); state != nil && state.Restricted {
		return nil, errors.New("account restricted; check Gemini Web")
	}
	if expected := file.Metadata().Email; expected == "" || !strings.EqualFold(c.Email(), expected) {
		return nil, errors.New("account identity mismatch; sign in again")
	}
	if q.Command == "run" && !c.TaskReady() {
		return nil, gemini.ErrTaskConsent
	}
	return c, nil
}

func remoteError(err error) error {
	var protocol *gemini.ProtocolError
	switch {
	case errors.Is(err, gemini.ErrTaskConsent):
		return gemini.ErrTaskConsent
	case errors.Is(err, context.DeadlineExceeded), errors.Is(err, context.Canceled):
		return err
	case gemini.IsAuthenticationError(err):
		return errors.New("Gemini Web session expired; sign in again")
	case errors.As(err, &protocol):
		return fmt.Errorf("Gemini Web error (HTTP %d, code %d)", protocol.HTTPStatus, protocol.Code)
	}
	return errors.New("Gemini Web request failed; check the network and login")
}

func taskName(name string) string {
	name = strings.ToLower(strings.TrimSpace(name))
	name = strings.TrimSuffix(name, " task")
	name = strings.TrimPrefix(name, "gemini ")
	return strings.TrimPrefix(name, "4 ")
}

func checkLabel(q query, label string) string {
	name := taskName(label)
	if name == "" || name == q.Model {
		return "unknown"
	}
	if name == q.Model+" "+q.Effort {
		return "matched"
	}
	return "mismatch"
}

func execute(ctx context.Context, c client, q query) (result, error) {
	out := result{Status: "not_sent"}
	if q.Command == "usage" {
		u, err := c.FetchUsage(ctx)
		if err != nil {
			return out, remoteError(err)
		}
		out.Status, out.Usage = "ok", &u
		return out, nil
	}
	models := map[string][]string{}
	var selected gemini.Model
	var level gemini.ThinkingLevel
	for _, m := range c.Models() {
		if m.Feature != gemini.FeatureTask || m.CustomAppID != "" || m.Gem != "" || m.TemporaryChat || m.AliasOf != "" {
			continue
		}
		name := taskName(m.DisplayName)
		if _, exists := models[name]; exists {
			return out, fmt.Errorf("ambiguous Task model %q", name)
		}
		levels := c.ChatThinkingLevels(m)
		models[name] = []string{}
		for _, v := range []gemini.ThinkingLevel{gemini.ThinkingLow, gemini.ThinkingMedium, gemini.ThinkingHigh} {
			if slices.Contains(m.ThinkingLevels, v) || slices.Contains(levels, v) {
				models[name] = append(models[name], v.String())
				if name == q.Model && q.Effort == v.String() {
					selected, level = m, v
				}
			}
		}
	}
	if q.Command == "models" {
		out.Status, out.Models = "ok", models
		return out, nil
	}
	if q.Command != "run" || selected.ID == "" {
		return out, errors.New("unsupported Task model or effort; check gemini-task models")
	}
	if !q.DryRun && (strings.TrimSpace(q.Prompt) == "" || utf8.RuneCountInString(q.Prompt) > gemini.MaxPromptLength) {
		return out, errors.New("prompt must contain 1–1000000 characters")
	}
	apps, err := c.ListCustomApps(ctx)
	if err != nil {
		return out, remoteError(err)
	}
	var linked gemini.CustomApp
	for _, a := range apps {
		if a.URL != q.Endpoint || a.State != 1 || !a.OAuth || a.ID == "" || a.Name == "" {
			continue
		}
		if linked.ID != "" {
			return out, errors.New("multiple connected apps match this Mac")
		}
		linked = a
	}
	if linked.ID == "" {
		return out, errors.New("no connected OAuth app matches this Mac; check Gemini Web connectors")
	}
	out.App = linked.Name
	u, err := c.FetchUsage(ctx)
	if err != nil {
		return out, remoteError(err)
	}
	for _, w := range []*gemini.UsageWindow{u.Current, u.Weekly} {
		if w != nil && w.UsedRatio >= 1 && (out.RetryAt == nil || w.ResetAt.After(*out.RetryAt)) {
			out.RetryAt = &w.ResetAt
		}
	}
	if out.RetryAt != nil {
		out.Status = "rate_limited"
		return out, errors.New("Gemini usage limit reached")
	}
	if q.DryRun {
		out.Status = "ready"
		return out, nil
	}
	c.SetLocalMCPApp(linked)
	request := gemini.GenerateRequest{
		Model: selected.ID + gemini.LocalModelSuffix, Feature: gemini.FeatureTask,
		ThinkingLevel: level, ThinkingExplicit: true, Prompt: q.Prompt,
		Conversation: gemini.NewConversationState(),
	}
	out.Status = "outcome_unknown"
	out.Verification = "unknown"
	err = c.Stream(ctx, request, func(e gemini.Event) error {
		switch e.Kind {
		case gemini.EventMetadata:
			if e.Metadata != nil && e.Metadata.ModelName != "" {
				label := e.Metadata.ModelName
				verdict := checkLabel(q, label)
				if out.Verification != "mismatch" && (verdict != "unknown" || out.Label == "") {
					out.Label, out.Verification = label, verdict
				}
			}
		case gemini.EventText:
			if e.Candidate == 0 {
				out.Text = e.Snapshot
			}
		case gemini.EventMCPTool:
			if e.Delta != "" && !slices.Contains(out.Tools, e.Delta) {
				out.Tools = append(out.Tools, e.Delta)
			}
		case gemini.EventError:
			if e.Err != nil {
				return e.Err
			}
		}
		return nil
	})
	if err != nil {
		var protocol *gemini.ProtocolError
		if errors.As(err, &protocol) && protocol.HTTPStatus == 429 {
			out.Status = "rate_limited"
		}
		return out, remoteError(err)
	}
	if out.Verification == "mismatch" {
		out.Status = "mismatch"
		return out, errors.New("response differs from requested model or effort; do not resubmit automatically")
	}
	if strings.TrimSpace(out.Text) == "" {
		return out, errors.New("no text returned; check the task on Gemini Web")
	}
	out.Status = "completed"
	return out, nil
}

func main() {
	ctx, stop := signal.NotifyContext(context.Background(), os.Interrupt, syscall.SIGTERM)
	defer stop()
	ctx, cancel := context.WithTimeout(ctx, 30*time.Minute)
	defer cancel()
	var q query
	out := result{Status: "not_sent"}
	if err := json.NewDecoder(os.Stdin).Decode(&q); err != nil {
		out.Error = "invalid request"
	} else if c, err := connect(ctx, q); err != nil {
		out.Error = err.Error()
	} else {
		defer c.CloseIdleConnections()
		out, err = execute(ctx, c, q)
		if err != nil {
			out.Error = err.Error()
		}
	}
	json.NewEncoder(os.Stdout).Encode(out)
}
