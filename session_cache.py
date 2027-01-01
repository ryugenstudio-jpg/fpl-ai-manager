"""Small browser-session caches. Explicit snapshot refresh clears all."""
from collections import OrderedDict
class SessionLRU:
    def __init__(self,limit):
        if limit<1: raise ValueError('limit harus positif')
        self.limit=limit
        self.data=OrderedDict()
        self.hits=0
        self.misses=0
    def get(self,key,loader):
        if key in self.data:
            self.hits+=1
            self.data.move_to_end(key)
            return self.data[key]
        self.misses+=1
        # Errors are not cached.
        value=loader()
        self.data[key]=value
        while len(self.data)>self.limit: self.data.popitem(last=False)
        return value
    def clear(self):
        self.data.clear()
        self.hits=0
        self.misses=0
