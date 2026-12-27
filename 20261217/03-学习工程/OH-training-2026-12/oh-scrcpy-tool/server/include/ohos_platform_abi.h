// Internal OH 6.1 interfaces use the platform libc++ namespace (__h), while
// public native SDK applications default to __n1. Do not alter the installed
// SDK; select the platform ABI before any C++ standard header is parsed and
// link to the matching device libc++.so. Used only by tools/build_server.py.
#include <__config_site>
#undef _LIBCPP_ABI_NAMESPACE
#define _LIBCPP_ABI_NAMESPACE __h
