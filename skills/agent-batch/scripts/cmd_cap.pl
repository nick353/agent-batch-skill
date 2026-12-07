#!/usr/bin/perl
# Smart command output cap wrapper for AI coding agents (macOS & Linux, zero external dependencies).
use strict;
use warnings;
use Fcntl qw(O_WRONLY O_CREAT O_EXCL);
use File::Path qw(make_path);

binmode(STDOUT, ":raw");
binmode(STDERR, ":raw");
$| = 1;

my $cmd = $ARGV[0];
exit 0 unless defined $cmd && length $cmd;

my $MAX_BYTES      = ($ENV{AGENT_BATCH_MAX_BYTES} && $ENV{AGENT_BATCH_MAX_BYTES} =~ /^\d+$/) ? int($ENV{AGENT_BATCH_MAX_BYTES}) : 10000;
my $MAX_LINES      = ($ENV{AGENT_BATCH_MAX_LINES} && $ENV{AGENT_BATCH_MAX_LINES} =~ /^\d+$/) ? int($ENV{AGENT_BATCH_MAX_LINES}) : 160;
my $HEAD_LINES     = 55;
my $HEAD_MAX_BYTES = 3500;
my $TAIL_LINES     = 55;
my $TAIL_MAX_BYTES = 3500;
my $DUMP_DIR       = $ENV{AGENT_BATCH_DUMP_DIR} || "/tmp/agent-batch-cmd-out";
my $SHELL_BIN      = (-x "/bin/zsh") ? "/bin/zsh" : ((-x "/bin/bash") ? "/bin/bash" : "/bin/sh");

sub trim_utf8_head {
  my ($s, $max_b) = @_;
  return $s if length($s) <= $max_b;
  my $cut = substr($s, 0, $max_b);
  chop $cut while length($cut) > 0 && (ord(substr($cut, -1)) & 0xC0) == 0x80;
  if (length($cut) > 0) {
    my $b = ord(substr($cut, -1));
    chop $cut if $b >= 0xC0;
  }
  return $cut;
}

sub trim_utf8_tail {
  my ($s, $max_b) = @_;
  return $s if length($s) <= $max_b;
  my $cut = substr($s, length($s) - $max_b);
  substr($cut, 0, 1, "") while length($cut) > 0 && (ord(substr($cut, 0, 1)) & 0xC0) == 0x80;
  return $cut;
}

pipe(my $rfh, my $wfh) or do { exec($SHELL_BIN, "-c", $cmd); exit 127; };
my $pid = fork();
if (!defined $pid) { close $rfh; close $wfh; exec($SHELL_BIN, "-c", $cmd); exit 127; }
if ($pid == 0) {
  close $rfh;
  open(STDOUT, ">&", $wfh) or exit 126;
  open(STDERR, ">&", $wfh) or exit 126;
  close $wfh;
  exec($SHELL_BIN, "-c", $cmd);
  exit 127;
}
close $wfh;
binmode($rfh, ":raw");

my ($total_bytes, $total_lines, $overflow, $head_bytes, $head_done, $head_printed_bytes, $tail_bytes) = (0, 0, 0, 0, 0, 0, 0);
my (@head_buf, @mid_buf, @tail_buf);
my ($dump_path, $dump_fh, $dump_ok) = ("", undef, 0);

sub push_tail {
  my ($seg) = @_;
  push @tail_buf, $seg;
  $tail_bytes += length($seg);
  while (@tail_buf > $TAIL_LINES || ($tail_bytes > $TAIL_MAX_BYTES && @tail_buf > 1)) {
    my $drop = shift @tail_buf;
    $tail_bytes -= length($drop);
  }
}

sub start_overflow {
  return if $overflow;
  $overflow = 1;
  eval { make_path($DUMP_DIR, { mode => 0700 }) unless -d $DUMP_DIR; };
  $dump_path = sprintf("%s/%d-%d.log", $DUMP_DIR, time(), $$);
  if (sysopen(my $fh, $dump_path, O_WRONLY | O_CREAT | O_EXCL, 0600)) {
    binmode($fh, ":raw");
    $dump_fh = $fh;
    $dump_ok = 1;
    for my $chunk (@head_buf, @mid_buf) {
      print $dump_fh $chunk or $dump_ok = 0;
    }
  }
  if ($head_printed_bytes == 0 && (@head_buf || @mid_buf)) {
    my $part = trim_utf8_head(join("", @head_buf, @mid_buf), $HEAD_MAX_BYTES);
    print STDOUT $part if length $part;
    $head_printed_bytes += length($part);
    $head_done = 1;
  }
  push_tail($_) for @mid_buf;
  @mid_buf = ();
  @head_buf = ();
}

my $carry = "";
while (1) {
  my $chunk = "";
  my $n = sysread($rfh, $chunk, 16384);
  last unless defined $n && $n > 0;
  $carry .= $chunk;
  while (1) {
    my $seg;
    if ($carry =~ s/\A([^\n]*\n)//) { $seg = $1; }
    elsif (length($carry) >= 4096) { $seg = substr($carry, 0, 4096, ""); }
    else { last; }
    $total_bytes += length($seg);
    $total_lines++ if substr($seg, -1) eq "\n";
    start_overflow() if !$overflow && ($total_bytes > $MAX_BYTES || $total_lines > $MAX_LINES);
    if (!$overflow) {
      if (!$head_done && @head_buf < $HEAD_LINES && ($head_bytes + length($seg)) <= $HEAD_MAX_BYTES) {
        push @head_buf, $seg;
        $head_bytes += length($seg);
      } else {
        $head_done = 1;
        push @mid_buf, $seg;
      }
    } else {
      if ($dump_fh && $dump_ok) { print $dump_fh $seg or $dump_ok = 0; }
      if (!$head_done && $head_printed_bytes < $HEAD_MAX_BYTES) {
        my $part = trim_utf8_head($seg, $HEAD_MAX_BYTES - $head_printed_bytes);
        print STDOUT $part if length $part;
        $head_printed_bytes += length($part);
        $head_done = 1;
      }
      push_tail($seg);
    }
  }
}
if (length $carry) {
  $total_bytes += length($carry);
  $total_lines++;
  start_overflow() if !$overflow && ($total_bytes > $MAX_BYTES || $total_lines > $MAX_LINES);
  if (!$overflow) { push @mid_buf, $carry; }
  else {
    if ($dump_fh && $dump_ok) { print $dump_fh $carry or $dump_ok = 0; }
    push_tail($carry);
  }
}
close $rfh;
if ($dump_fh) { close($dump_fh) or $dump_ok = 0; }

if (!$overflow) {
  print STDOUT $_ for @head_buf, @mid_buf;
} else {
  my $kb = sprintf("%.1f", $total_bytes / 1024.0);
  my $note = $dump_ok ? "Full log: ${dump_path} (slice needed lines only)" : "Full log dump unavailable";
  my $tail_joined = trim_utf8_tail(join("", @tail_buf), $TAIL_MAX_BYTES);
  print STDOUT "\n... [Output capped at 10KB/160L: total ${total_lines} lines / ${kb}KB. ${note}] ...\n";
  print STDOUT $tail_joined if length $tail_joined;
}

waitpid($pid, 0);
my $st = $?;
exit(128 + ($st & 127)) if ($st & 127);
exit($st >> 8);
