from django.core.files.base import ContentFile
from django.core.files.storage import Storage
from vercel.blob import sync as blob


class VercelBlobStorage(Storage):
    def __init__(self, access="public"):
        self.access = access

    def _open(self, name, mode="rb"):
        result = blob.get_blob(name, access=self.access)
        return ContentFile(result.body, name=name)

    def _save(self, name, content):
        result = blob.put_blob(
            name,
            content.read(),
            access=self.access,
            content_type=getattr(content, "content_type", None),
            add_random_suffix=True,
        )
        return result.url

    def delete(self, name):
        blob.delete_blob(name)

    def exists(self, name):
        try:
            blob.head_blob(name)
        except blob.BlobNotFoundError:
            return False
        return True

    def size(self, name):
        return blob.head_blob(name).size

    def url(self, name):
        if name.startswith(("http://", "https://")):
            return name
        return blob.head_blob(name).url
