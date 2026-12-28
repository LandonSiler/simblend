# SPDX-License-Identifier: GPL-3.0-or-later
def const(x):
    return x


def native(f):
    return f


viper = native


def alloc_emergency_exception_buf(_size):
    pass


def schedule(func, arg):
    func(arg)


def mem_info(*_args):
    pass
