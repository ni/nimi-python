# These dictionaries are applied to the generated attributes dictionary at build time
# Any changes to the API should be made here. attributes.py is code generated

attributes_override_metadata = {
    1250004: {
        'documentation': {
            'description': '''Specifies the settling time for the switch device associated with this session.
This setting applies to all channels on the device; settling times cannot be
configured independently for individual channels.

When setting this property, specify a duration or a floating-point value in
seconds. The driver may coerce the requested value to a supported settling time.''',
            'note': '''NI PXI-2501/2503/2565/2590/2591 Users--the actual delay during scanning is
the greater of the settling time and :py:attr:`niswitch.Session.scan_delay`.''',
            'tip': '''Use :py:attr:`niswitch.Session.settling_time` to read or configure this
setting. Setting this property through ``session.channels[...]`` applies the
value to all channels on the switch device associated with this session.''',
        },
    },
}
