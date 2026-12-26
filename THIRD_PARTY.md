# Runtime components

The MIT license in this repository covers the original bridge code only. Third-party components retain their own licenses. The build reads public Linux amd64 images and one Alpine package by checksum. See build.py for immutable inputs and exact file selection.

- [Shairport Sync](https://github.com/mikebrady/shairport-sync) 5.9 and [NQPTP](https://github.com/mikebrady/nqptp) 1.2.9 come from the upstream [container build](https://github.com/mikebrady/shairport-sync/tree/master/docker), including its FFmpeg libraries, Avahi, D-Bus and Alpine runtime. See [upstream licensing](https://github.com/mikebrady/shairport-sync/blob/master/LICENSES) and [Alpine sources](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.23-stable).
- [CPython](https://github.com/python/cpython/tree/3.13) and selected runtime libraries come from the [official Python image](https://github.com/docker-library/python). Python is distributed under the [PSF license](https://docs.python.org/3/license.html).
- [LAME](https://lame.sourceforge.io/) 3.100 is invoked as a separate executable. See the [Alpine build recipe](https://gitlab.alpinelinux.org/alpine/aports/-/tree/3.23-stable/main/lame) and [upstream source and license](https://sourceforge.net/projects/lame/files/lame/3.100/).
