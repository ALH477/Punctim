# SPDX-License-Identifier: LGPL-3.0-only
#
# Certifies DCF::SSTV byte-for-byte against the cross-language golden vectors in
# Documentation/sstv_vectors.json: all framing cases (packetize) and all
# reassembly scenarios. Core-module only (JSON::PP + Test::More).
#   prove -l t/sstv.t            (from the perl/ directory)

use strict;
use warnings;
use Test::More;
use JSON::PP qw(decode_json);
use FindBin;
use lib "$FindBin::Bin/../lib";
use DCF::SSTV qw(packetize channel_id MAX_PAYLOAD MAX_IMAGE_ID FMT_JPEG);

my @candidates = (
    "$FindBin::Bin/../../Documentation/sstv_vectors.json",
    "$FindBin::Bin/../../python/MCP/sstv_vectors.json",
);
my ($path) = grep { -e $_ } @candidates;
BAIL_OUT("sstv_vectors.json not found") unless $path;

open my $fh, '<:raw', $path or BAIL_OUT("open $path: $!");
local $/;
my $sv = decode_json(<$fh>);
close $fh;

# 1. packetize matches every framing case byte-for-byte
my $framing = $sv->{framing};
for my $i (0 .. $#$framing) {
    my $c = $framing->[$i];
    my $pl = pack('H*', $c->{payload});
    my @frames = packetize($pl, $c->{image_id}, $c->{ts_us}, $c->{src}, $c->{dst},
                           $c->{format_id}, $c->{flags});
    is(scalar(@frames), scalar(@{ $c->{frames} }), "framing[$i] frame count");
    for my $k (0 .. $#frames) {
        is(unpack('H*', $frames[$k]), lc($c->{frames}[$k]),
           "framing[$i] frame $k bytes");
    }
}

# 2. reassembly scenarios
my $reasm = $sv->{reassembly};
for my $i (0 .. $#$reasm) {
    my $sc = $reasm->[$i];
    my $r  = DCF::SSTV->new();
    my @images;
    for my $hf (@{ $sc->{input_frames} }) {
        my ($e) = $r->handle_frame(pack('H*', $hf));
        push @images, $e if $e && $e->{event} eq 'image';
    }
    my @lost = grep { $_->{event} eq 'lost' } $r->finalize();

    is(scalar(@images), scalar(@{ $sc->{images} }),
       "reassembly[$i] ($sc->{name}) image count");
    for my $k (0 .. $#images) {
        my ($got, $want) = ($images[$k], $sc->{images}[$k]);
        is(unpack('H*', $got->{data}), lc($want->{payload}),
           "reassembly[$i] ($sc->{name}) image $k bytes");
        is($got->{format_id}, $want->{format_id},
           "reassembly[$i] ($sc->{name}) image $k format_id");
        is($got->{src}, $want->{src}, "reassembly[$i] ($sc->{name}) image $k src");
    }
    my @lost_ids = sort { $a <=> $b } map { $_->{image_id} } @lost;
    is_deeply(\@lost_ids,
              [sort { $a <=> $b } @{ $sc->{lost} // [] }],
              "reassembly[$i] ($sc->{name}) lost ids");
}

# 3. channel_id + the 8188-byte rail + over-cap rejection
is(channel_id(undef), 0xFFFF, 'channel_id(undef) is broadcast');
is(channel_id('sstv'), channel_id('sstv'), 'channel_id is deterministic');
{
    my @big = packetize('x' x MAX_PAYLOAD, MAX_IMAGE_ID, 0, 1, 0xFFFF, FMT_JPEG);
    is(scalar(@big), 1 + 2047, 'max image is 2048 frames (descriptor + 2047)');
    eval { packetize('x' x (MAX_PAYLOAD + 1), 0, 0, 1, 0xFFFF) };
    like($@, qr/exceeds/, 'over-cap image dies');

    my $r = DCF::SSTV->new();
    my ($got);
    for my $f (@big) {
        my ($e) = $r->handle_frame($f);
        $got = $e if $e;
    }
    is(length($got->{data}), MAX_PAYLOAD, '8188-byte image round-trips');
    is($got->{image_id}, MAX_IMAGE_ID, 'image_id 31 round-trips');
}

done_testing();
