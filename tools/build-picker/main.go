package main

import (
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
)

type target struct {
	os   string
	arch string
}

var targets = []target{
	{os: "windows", arch: "amd64"},
	{os: "windows", arch: "arm64"},
	{os: "darwin", arch: "amd64"},
	{os: "darwin", arch: "arm64"},
	{os: "linux", arch: "amd64"},
	{os: "linux", arch: "arm64"},
}

func main() {
	root, err := os.Getwd()
	if err != nil {
		fail(err)
	}
	for _, item := range targets {
		name := fmt.Sprintf("pick-quiz-file-%s-%s", item.os, item.arch)
		if item.os == "windows" {
			name += ".exe"
		}
		output := filepath.Join(root, "skills", "grill-me", "bin", name)
		if err := os.MkdirAll(filepath.Dir(output), 0o755); err != nil {
			fail(err)
		}
		command := exec.Command(
			"go", "build", "-trimpath", "-buildvcs=false", "-ldflags=-s -w -buildid=", "-o", output, "./cmd/pick-quiz-file",
		)
		command.Dir = root
		command.Env = append(os.Environ(), "CGO_ENABLED=0", "GOOS="+item.os, "GOARCH="+item.arch)
		command.Stdout = os.Stdout
		command.Stderr = os.Stderr
		if err := command.Run(); err != nil {
			fail(fmt.Errorf("build %s/%s: %w", item.os, item.arch, err))
		}
		if item.os != "windows" {
			if err := os.Chmod(output, 0o755); err != nil {
				fail(err)
			}
		}
		fmt.Printf("built %s\n", filepath.ToSlash(output))
	}
}

func fail(err error) {
	fmt.Fprintln(os.Stderr, err)
	os.Exit(1)
}
