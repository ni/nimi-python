# These dictionaries are applied to the generated attributes dictionary at build time
# Any changes to the API should be made here. attributes.py is code generated

attributes_override_metadata = {
    1250004: {
        'documentation': {
            'description': '''This property returns the maximum length of time after you make a connection
until the signal flowing through the channel settles. The units are seconds.

This setting applies to all channels on the device; settling times cannot be
configured independently for individual channels.''',
            'note': '''NI PXI-2501/2503/2565/2590/2591 Users--the actual delay will always be
the greater value of the settling time and the value you specify as the scan delay.''',
            'tip': '''This property can be set or get through specific channels within your :py:class:`niswitch.Session` instance.
Use Python index notation on the repeated-capabilities container ``channels`` to specify a subset.

Example: :py:attr:`my_session.channels[ ... ].settling_time`

Setting this property through ``session.channels[...]`` applies the
value to all channels on the switch device associated with this session.

To set/get on all channels, you can call the property directly on the :py:class:`niswitch.Session`.

Example: :py:attr:`my_session.settling_time`''',
        },
    },
}
