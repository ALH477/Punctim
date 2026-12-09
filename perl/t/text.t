# SPDX-License-Identifier: LGPL-3.0-only
#
# Certifies DCF::Text byte-for-byte against the cross-language golden vectors in
# Documentation/text_vectors.json: all framing cases (packetize) and all
# reassembly scenarios (in-order, reordered, duplicate, loss + finalize).
# Core-module only (JSON::PP + Test::More).
#   prove -l t/text.t            (from the perl/ directory)

use strict;
use warnings;
use Test::More;
use JSON::PP qw(decode_json);
use FindBin;
use lib "$FindBin::Bin/../lib";
use DCF::Text qw(packetize channel_id MAX_PAYLOAD);

my @candidates = (
    "$FindBin::Bin/../../Documentation/text_vectors.json",
    "$FindBin::Bin/../../python/MCP/text_vectors.json",
);
my ($path) = grep { -e $_ } @candidates;
BAIL_OUT("text_vectors.json not found") unless $path;

open my $fh, '<:raw', $path or BAIL_OUT("open $path: $!");
local $/;
my $tv = decode_json(<$fh>);
close $fh;

# 1. packetize matches every framing case byte-for-byte
my $framing = $tv->{framing};
for my $i (0 .. $#$framing) {
    my $c    = $framing->[$i];
    my $pl   = pack('H*', $c->{payload});
    my @frames = packetize($pl, $c->{packet_id}, $c->{ts_us}, $c->{src}, $c->{dst},
                           $c->{flags});
    is(scalar(@frames), scalar(@{ $c->{frames} }), "framing[$i] frame count");
    for my $k (0 .. $#frames) {
        is(unpack('H*', $frames[$k]), lc($c->{frames}[$k]),
           "framing[$i] frame $k bytes");
    }
}

# 2. reassembly scenarios
my $reasm = $tv->{reassembly};
for my $i (0 .. $#$reasm) {
    my $sc = $reasm->[$i];
    my $r  = DCF::Text->new();
    my @messages;
    for my $fh2 (@{ $sc->{input_frames} }) {
        my ($e) = $r->handle_frame(pack('H*', $fh2));
        push @messages, $e if $e && $e->{event} eq 'message';
    }
    my @lost = grep { $_->{event} eq 'lost' } $r->finalize();

    is(scalar(@messages), scalar(@{ $sc->{messages} }),
       "reassembly[$i] ($sc->{name}) message count");
    for my $k (0 .. $#messages) {
        my ($got, $want) = ($messages[$k], $sc->{messages}[$k]);
        is($got->{text}, $want->{text}, "reassembly[$i] ($sc->{name}) msg $k text");
        is($got->{src}, $want->{src}, "reassembly[$i] ($sc->{name}) msg $k src");
        is($got->{dst}, $want->{dst}, "reassembly[$i] ($sc->{name}) msg $k dst");
    }
    my @lost_ids = sort { $a <=> $b } map { $_->{packet_id} } @lost;
    is_deeply(\@lost_ids,
              [sort { $a <=> $b } @{ $sc->{lost} // [] }],
              "reassembly[$i] ($sc->{name}) lost ids");
}

# 3. channel_id: passphrase -> crc16 rendezvous dst (and the broadcast default)
is(channel_id(undef), 0xFFFF, 'channel_id(undef) is broadcast');
is(channel_id(''), 0xFFFF, 'channel_id("") is broadcast');
is(channel_id('duet'), DCF::Text::channel_id('duet'), 'channel_id is deterministic');
isnt(channel_id('duet'), channel_id('other'), 'distinct channels map apart');

# 4. bounds: the 4092-byte rail and the over-cap rejection
{
    my @big = packetize('x' x MAX_PAYLOAD, 1, 0, 1, 0xFFFF);
    is(scalar(@big), 1 + 1023, 'max payload is 1024 frames (descriptor + 1023)');
    eval { packetize('x' x (MAX_PAYLOAD + 1), 1, 0, 1, 0xFFFF) };
    like($@, qr/exceeds/, 'over-cap message dies');

    my $r = DCF::Text->new();
    my ($m);
    for my $f (@big) {
        my ($e) = $r->handle_frame($f);
        $m = $e if $e;
    }
    is(length($m->{text}), MAX_PAYLOAD, '4092-byte message round-trips');
}

done_testing();
