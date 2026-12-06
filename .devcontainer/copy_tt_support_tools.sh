#!/bin/sh

# Install the image's support tools once. Keep an existing workspace checkout.
if [ ! -e tt ] && [ ! -L tt ]; then
    cp -R /ttsetup/tt-support-tools tt
fi
