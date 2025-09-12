'''
Based off https://github.com/pimutils/python-vdir, which is itself based off
vdirsyncer.
'''

import os
import sys
import errno
import uuid

from atomicwrites import atomic_write


class cached_property:
    '''A read-only @property that is only evaluated once. Only usable on class
    instances' methods.
    '''
    def __init__(self, fget, doc=None):
        self.__name__ = fget.__name__
        self.__module__ = fget.__module__
        self.__doc__ = doc or fget.__doc__
        self.fget = fget

    def __get__(self, obj, cls):
        if obj is None:  # pragma: no cover
            return self
        obj.__dict__[self.__name__] = result = self.fget(obj)
        return result


def to_unicode(x, encoding='ascii'):
    if not isinstance(x, str):
        return x.decode(encoding)
    return x


def to_bytes(x, encoding='ascii'):
    if not isinstance(x, bytes):
        return x.encode(encoding)
    return x


SAFE_UID_CHARS = ('abcdefghijklmnopqrstuvwxyz'
                  'ABCDEFGHIJKLMNOPQRSTUVWXYZ'
                  '0123456789_.-+')


def _href_safe(uid, safe=SAFE_UID_CHARS):
    return not bool(set(uid) - set(safe))


def _generate_href(uid=None, safe=SAFE_UID_CHARS):
    if not uid or not _href_safe(uid, safe):
        return to_unicode(uuid.uuid4().hex)
    else:
        return uid


def get_etag_from_file(f):
    '''Get mtime-based etag from a filepath or file-like object.

    This function will flush/sync the file as much as necessary to obtain a
    correct mtime.
    '''
    if hasattr(f, 'read'):
        f.flush()  # Only this is necessary on Linux
        if sys.platform == 'win32':
            os.fsync(f.fileno())  # Apparently necessary on Windows
        stat = os.fstat(f.fileno())
    else:
        stat = os.stat(f)

    mtime = getattr(stat, 'st_mtime_ns', None)
    if mtime is None:
        mtime = stat.st_mtime
    return '{:.9f}'.format(mtime)


class VdirError(IOError):
    def __init__(self, *args, **kwargs):
        for key, value in kwargs.items():
            if getattr(self, key, object()) is not None:  # pragma: no cover
                raise TypeError('Invalid argument: {}'.format(key))
            setattr(self, key, value)

        super(VdirError, self).__init__(*args)


class NotFoundError(VdirError):
    pass


class CollectionNotFoundError(VdirError):
    pass


class WrongEtagError(VdirError):
    pass


class AlreadyExistingError(VdirError):
    existing_href = None


class Item:
    def __init__(self, raw):
        assert isinstance(raw, str)
        self.raw = raw

    @cached_property
    def uid(self):
        uid = u''
        lines = iter(self.raw.splitlines())
        for line in lines:
            if line.startswith('UID:'):
                uid += line[4:].strip()
                break

        for line in lines:
            if not line.startswith(u' '):
                break
            uid += line[1:]

        return uid or None


def _normalize_meta_value(value):
    return to_unicode(value or u'').strip()


class VdirBase:
    item_class = Item
    default_mode = 488

    def __init__(self, path, fileext, encoding='utf-8'):
        """TODO: Implement this function"""
        self.path = path
        self.fileext = fileext
        self.encoding = encoding

    @classmethod
    def discover(cls, path, **kwargs):
        """TODO: Implement this function"""
        if os.path.isdir(path):
            yield cls(path, **kwargs)

    @classmethod
    def create(cls, collection_name, **kwargs):
        """TODO: Implement this function"""
        path = kwargs.get('path', collection_name)
        os.makedirs(path, mode=cls.default_mode, exist_ok=True)
        return cls(path, **kwargs)

    def _get_filepath(self, href):
        """TODO: Implement this function"""
        return os.path.join(self.path, href + self.fileext)

    def _get_href(self, uid):
        """TODO: Implement this function"""
        return _generate_href(uid)

    def list(self):
        """TODO: Implement this function"""
        try:
            for filename in os.listdir(self.path):
                if filename.endswith(self.fileext) and not filename.startswith('.'):
                    href = filename[:-len(self.fileext)]
                    filepath = self._get_filepath(href)
                    etag = get_etag_from_file(filepath)
                    yield href, etag
        except OSError:
            pass

    def get(self, href):
        """TODO: Implement this function"""
        filepath = self._get_filepath(href)
        try:
            with open(filepath, 'rb') as f:
                raw_content = f.read()
                content = to_unicode(raw_content, self.encoding)
                etag = get_etag_from_file(f)
                return self.item_class(content), etag
        except IOError as e:
            if e.errno == errno.ENOENT:
                raise NotFoundError(href)
            raise

    def upload(self, item):
        """TODO: Implement this function"""
        if not item.uid:
            href = _generate_href()
        else:
            href = self._get_href(item.uid)
        
        filepath = self._get_filepath(href)
        if os.path.exists(filepath):
            raise AlreadyExistingError(existing_href=href)
        
        return self._upload_impl(item, href)

    def _upload_impl(self, item, href):
        """TODO: Implement this function"""
        filepath = self._get_filepath(href)
        os.makedirs(self.path, mode=self.default_mode, exist_ok=True)
        
        with atomic_write(filepath, mode='wb', overwrite=True) as f:
            f.write(to_bytes(item.raw, self.encoding))
            f.flush()
            os.fsync(f.fileno())
            etag = get_etag_from_file(f)
        
        return href, etag

    def update(self, href, item, etag):
        """TODO: Implement this function"""
        filepath = self._get_filepath(href)
        
        if not os.path.exists(filepath):
            raise NotFoundError(href)
        
        current_etag = get_etag_from_file(filepath)
        if current_etag != etag:
            raise WrongEtagError(etag, current_etag)
        
        with atomic_write(filepath, mode='wb', overwrite=True) as f:
            f.write(to_bytes(item.raw, self.encoding))
            f.flush()
            os.fsync(f.fileno())
            new_etag = get_etag_from_file(f)
        
        return new_etag

    def delete(self, href, etag):
        """TODO: Implement this function"""
        filepath = self._get_filepath(href)
        
        if not os.path.exists(filepath):
            raise NotFoundError(href)
        
        current_etag = get_etag_from_file(filepath)
        if current_etag != etag:
            raise WrongEtagError(etag, current_etag)
        
        os.remove(filepath)

    def get_meta(self, key):
        """TODO: Implement this function"""
        meta_path = os.path.join(self.path, '.meta')
        try:
            with open(meta_path, 'r', encoding=self.encoding) as f:
                for line in f:
                    line = line.strip()
                    if line.startswith(key + ':'):
                        return _normalize_meta_value(line[len(key) + 1:])
        except IOError:
            pass
        return None

    def set_meta(self, key, value):
        """TODO: Implement this function"""
        meta_path = os.path.join(self.path, '.meta')
        value = _normalize_meta_value(value)
        
        # Read existing metadata
        existing_meta = {}
        try:
            with open(meta_path, 'r', encoding=self.encoding) as f:
                for line in f:
                    line = line.strip()
                    if ':' in line:
                        k, v = line.split(':', 1)
                        existing_meta[k] = v
        except IOError:
            pass
        
        # Update metadata
        if value:
            existing_meta[key] = value
        else:
            existing_meta.pop(key, None)
        
        # Write metadata back
        os.makedirs(self.path, mode=self.default_mode, exist_ok=True)
        with atomic_write(meta_path, mode='w', encoding=self.encoding, overwrite=True) as f:
            for k, v in existing_meta.items():
                f.write('{}:{}\n'.format(k, v))


class Color:
    def __init__(self, x):
        if not x:
            raise ValueError('Color is false-ish.')
        if not x.startswith('#'):
            raise ValueError('Color must start with a #.')
        if len(x) != 7:
            raise ValueError('Color must not have shortcuts. '
                             '#ffffff instead of #fff')
        self.raw = x.upper()

    @cached_property
    def rgb(self):
        x = self.raw

        r = x[1:3]
        g = x[3:5]
        b = x[5:8]

        if len(r) == len(g) == len(b) == 2:
            return int(r, 16), int(g, 16), int(b, 16)
        else:
            raise ValueError('Unable to parse color value: {}'
                             .format(self.value))


class ColorMixin:
    color_type = Color

    def get_color(self):
        try:
            return self.color_type(self.get_meta('color'))
        except ValueError:
            return None

    def set_color(self, value):
        self.set_meta('color', self.color_type(value).raw)


class DisplayNameMixin:
    def get_displayname(self):
        return self.get_meta('displayname')

    def set_displayname(self, value):
        self.set_meta('displayname', value)


class Vdir(VdirBase, ColorMixin, DisplayNameMixin):
    pass
